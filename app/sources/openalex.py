import time

import httpx

from app.cache import cached
from app.config import settings
from app.schemas import Paper

OPENALEX_URL = "https://api.openalex.org/works"
MAX_RETRIES = 5


def rebuild_abstract(index: dict | None) -> str:
    words = [(pos, word) for word, positions in (index or {}).items() for pos in positions]
    return " ".join(word for _, word in sorted(words))


def fetch_with_retry(params: dict) -> list[dict]:
    request_params = {
        **params,
        "api_key": settings.openalex_api_key,
    }

    for attempt in range(MAX_RETRIES + 1):
        try:
            response = httpx.get(
                OPENALEX_URL,
                params=request_params,
                timeout=30,
            )

            if response.status_code == 429:
                try:
                    error_data = response.json()
                except ValueError:
                    error_data = {}

                reason = error_data.get("reason", "unknown")

                # A daily budget cannot be fixed by a short retry.
                if reason == "daily_budget":
                    raise RuntimeError(
                        "OpenAlex daily API budget exhausted. "
                        "Check your OpenAlex usage and reset time."
                    )

                if attempt == MAX_RETRIES:
                    raise RuntimeError(
                        "OpenAlex rate limit exceeded after "
                        f"{MAX_RETRIES} retries. "
                        "Try again later. Reason: {reason}"
                    )

                retry_after = response.headers.get("Retry-After")

                try:
                    delay = float(retry_after) if retry_after else 2**attempt
                except ValueError:
                    delay = 2**attempt

                # Prevent excessively short or unreasonable waits.
                delay = max(1.0, min(delay, 60.0))

                print(
                    f"OpenAlex rate limited. Retrying in {delay:.1f}s ({attempt + 1}/{MAX_RETRIES})"
                )

                time.sleep(delay)
                continue

            if response.status_code >= 500:
                if attempt == MAX_RETRIES:
                    raise RuntimeError(f"OpenAlex server error: {response.status_code}")

                delay = min(2**attempt, 30)

                print(f"OpenAlex server error ({response.status_code}). Retrying in {delay}s.")

                time.sleep(delay)
                continue

            if response.is_error:
                raise RuntimeError(
                    f"OpenAlex returned HTTP {response.status_code}. "
                    "Check your API configuration and request parameters."
                )

            data = response.json()
            return data.get("results", [])

        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            if attempt == MAX_RETRIES:
                raise RuntimeError(
                    "OpenAlex request failed after repeated network errors."
                ) from exc

            delay = min(2**attempt, 30)

            print(f"OpenAlex connection issue. Retrying in {delay}s ({attempt + 1}/{MAX_RETRIES})")

            time.sleep(delay)

    raise RuntimeError("OpenAlex request failed unexpectedly.")


def search(query: str, limit: int = 4) -> list[Paper]:
    params = {
        "search": query,
        "per_page": limit,
        "filter": "has_abstract:true",
    }

    def fetch():
        return fetch_with_retry(params)

    return [
        Paper(
            title=item.get("title") or "Untitled",
            abstract=rebuild_abstract(item.get("abstract_inverted_index")),
            year=item.get("publication_year"),
            url=item.get("doi") or item["id"],
            doi=item.get("doi"),
            source="openalex",
            pdf_url=(item.get("best_oa_location") or {}).get("pdf_url"),
        )
        for item in cached("openalex", params, fetch)
    ]
