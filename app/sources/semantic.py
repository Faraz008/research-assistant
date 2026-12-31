import time

import httpx

from app.cache import cached
from app.config import settings
from app.schemas import Paper


def search(query: str, limit: int = 4) -> list[Paper]:
    params = {
        "query": query,
        "limit": limit,
        "fields": "title,abstract,year,url,externalIds,openAccessPdf",
    }

    def fetch():
        time.sleep(1.1)
        key = settings.semantic_scholar_api_key

        try:
            response = httpx.get(
                "https://api.semanticscholar.org/graph/v1/paper/search",
                params=params,
                headers={"x-api-key": key} if key else {},
                timeout=30,
            )

            if response.status_code == 429:
                print("Semantic Scholar rate limit reached (429). Skipping source temporarily.")
                return []

            response.raise_for_status()
            return response.json().get("data", [])

        except httpx.HTTPStatusError as exc:
            print(f"Semantic Scholar HTTP error: {exc.response.status_code}")
            return []

        except httpx.RequestError as exc:
            print(f"Semantic Scholar request failed: {exc}")
            return []

    papers = []

    for item in cached("semantic", params, fetch):
        doi = (item.get("externalIds") or {}).get("DOI")

        papers.append(
            Paper(
                title=item.get("title") or "Untitled",
                abstract=item.get("abstract") or "",
                year=item.get("year"),
                url=item.get("url") or "",
                doi=doi,
                pdf_url=(item.get("openAccessPdf") or {}).get("url") or None,
                source="semanticscholar",
            )
        )

    return papers
