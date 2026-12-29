import re
import time

import httpx
from google.genai.errors import APIError as GeminiAPIError
from openai import APIError as OpenAIAPIError
from pydantic import BaseModel, ValidationError

from app.cache import cached
from app.config import settings
from app.providers import gemini, groq

PROVIDERS = {
    "gemini": gemini.call,
    "groq": groq.call,
}

MIN_GAP = {
    "gemini": 5.0,
    "groq": 7.0,
}

PROVIDER_ERRORS = (
    httpx.HTTPError,
    TimeoutError,
    ConnectionError,
    GeminiAPIError,
    OpenAIAPIError,
)

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}

MAX_ATTEMPTS = 3

_last_call: dict[str, float] = {}
CALL_LOG: list[dict] = []


def _get_status_code(error: Exception) -> int | None:
    """Extract HTTP status code from provider errors."""

    candidates = [
        getattr(error, "status_code", None),
        getattr(error, "code", None),
        getattr(getattr(error, "response", None), "status_code", None),
    ]

    for candidate in candidates:
        if isinstance(candidate, int):
            return candidate

        if candidate is not None:
            match = re.search(
                r"\b(408|429|500|502|503|504)\b",
                str(candidate),
            )

            if match:
                return int(match.group(1))

    return None


def _wait_for_rate_limit(provider: str) -> None:
    """Maintain minimum interval between provider calls."""

    elapsed = time.monotonic() - _last_call.get(provider, 0)
    wait = MIN_GAP[provider] - elapsed

    if wait > 0:
        time.sleep(wait)


def _send(
    provider: str,
    system: str,
    prompt: str,
    schema: dict,
) -> str:
    """Send an LLM request with bounded retries."""

    for attempt in range(MAX_ATTEMPTS):
        _wait_for_rate_limit(provider)
        _last_call[provider] = time.monotonic()

        try:
            text, tokens_in, tokens_out = PROVIDERS[provider](
                system,
                prompt,
                schema,
            )

            if not text:
                raise ValueError(f"{provider} returned an empty response.")

            CALL_LOG.append(
                {
                    "provider": provider,
                    "in": tokens_in,
                    "out": tokens_out,
                }
            )

            return text

        except PROVIDER_ERRORS as error:
            status = _get_status_code(error)

            if status not in RETRYABLE_STATUS_CODES:
                raise

            if attempt == MAX_ATTEMPTS - 1:
                raise

            delay = min(5 * (2**attempt), 30)

            print(
                f"{provider} returned HTTP {status}. "
                f"Retrying in {delay}s "
                f"({attempt + 1}/{MAX_ATTEMPTS - 1})."
            )

            time.sleep(delay)

    raise RuntimeError(f"{provider} request failed unexpectedly.")


def _send_with_fallback(
    primary: str,
    system: str,
    prompt: str,
    schema: dict,
) -> str:
    """Try primary provider, then configured alternatives."""

    providers = [
        primary,
        *[name for name in PROVIDERS if name != primary],
    ]

    failures = []

    for provider in providers:
        try:
            return _send(
                provider,
                system,
                prompt,
                schema,
            )

        except PROVIDER_ERRORS as error:
            status = _get_status_code(error)

            message = f"{provider}: {type(error).__name__}" + (
                f" (HTTP {status})" if status else ""
            )

            failures.append(message)

            print(f"{provider} failed: {message}. Trying the next configured provider.")

    raise RuntimeError("All configured LLM providers failed: " + "; ".join(failures))


def ask(
    system: str,
    prompt: str,
    output: type[BaseModel],
    provider: str | None = None,
):
    """Generate, cache, and validate a structured LLM response."""

    primary = provider or settings.llm_provider

    if primary not in PROVIDERS:
        raise ValueError(f"Unknown LLM provider: {primary}. Available providers: {list(PROVIDERS)}")

    schema = output.model_json_schema()

    def generate():
        text = _send_with_fallback(
            primary,
            system,
            prompt,
            schema,
        )

        try:
            return output.model_validate_json(text).model_dump()

        except ValidationError as error:
            print("LLM returned invalid JSON. Attempting one structured-output repair.")

            repair = (
                f"{prompt}\n\n"
                f"Your last answer was invalid: {error}\n"
                "Return corrected JSON matching the required schema."
            )

            text = _send_with_fallback(
                primary,
                system,
                repair,
                schema,
            )

            return output.model_validate_json(text).model_dump()

    model = getattr(
        settings,
        f"{primary}_model",
        primary,
    )

    request = {
        "provider": primary,
        "model": model,
        "system": system,
        "prompt": prompt,
        "schema": schema,
    }

    result = cached(
        "llm",
        request,
        generate,
    )

    return output.model_validate(result)
