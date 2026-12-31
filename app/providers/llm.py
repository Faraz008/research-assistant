import time

from pydantic import BaseModel

from app.cache import cached
from app.config import settings
from app.engine import usage
from app.engine.errors import status_of
from app.providers import gemini, groq

PROVIDERS = {"gemini": gemini.call, "groq": groq.call}
MIN_GAP = {"gemini": 5.0, "groq": 20.0}

_last_call: dict[str, float] = {}
CALL_LOG: list[dict] = []


def _send(provider, system, prompt, schema):
    """Send one provider request and record its usage."""
    usage.reserve()

    gap = MIN_GAP[provider]

    if gap and usage.current.get():
        wait = usage.take_slot(provider, gap)
    else:
        wait = gap - (time.monotonic() - _last_call.get(provider, 0))

    if wait > 0:
        time.sleep(wait)

    _last_call[provider] = start = time.monotonic()

    try:
        text, tokens_in, tokens_out = PROVIDERS[provider](
            system,
            prompt,
            schema,
        )
    except Exception as error:
        latency = int((time.monotonic() - start) * 1000)

        usage.record(
            provider,
            0,
            0,
            latency,
            f"error {status_of(error)}",
        )

        raise

    tokens_in, tokens_out = tokens_in or 0, tokens_out or 0
    latency = int((time.monotonic() - start) * 1000)

    usage.record(
        provider,
        tokens_in,
        tokens_out,
        latency,
        "ok",
    )

    CALL_LOG.append(
        {
            "provider": provider,
            "in": tokens_in,
            "out": tokens_out,
        }
    )

    return text


def _validated(provider, system, prompt, output, check):
    """Generate structured output and validate it before caching."""
    schema = output.model_json_schema()
    message = prompt

    for attempt in range(2):
        text = _send(provider, system, message, schema)

        try:
            result = output.model_validate_json(text)

            if check:
                check(result)

            return result.model_dump()

        except ValueError as error:
            if attempt == 1:
                raise

            message = f"{prompt}\n\nYour last answer was invalid: {error}\nReturn corrected JSON."


def ask(
    system: str,
    prompt: str,
    output: type[BaseModel],
    provider=None,
    check=None,
):
    """Generate, validate, and cache a structured LLM response."""
    first = settings.llm_provider

    chain = [provider] if provider else [first] + [p for p in ("gemini", "groq") if p != first]

    for position, name in enumerate(chain):
        request = {
            "provider": name,
            "model": getattr(settings, f"{name}_model", name),
            "system": system,
            "prompt": prompt,
            "schema": output.model_json_schema(),
        }

        try:
            value = cached(
                "llm",
                request,
                lambda name=name: _validated(
                    name,
                    system,
                    prompt,
                    output,
                    check,
                ),
            )

            return output.model_validate(value)

        except Exception as error:
            temporary = status_of(error) in {
                408,
                429,
                500,
                502,
                503,
                504,
                None,
            }

            budget = type(error).__name__ == "BudgetExceeded"

            if budget or not temporary or position == len(chain) - 1:
                raise

            print(f"{name} failed, trying the next provider")
