import httpx

from app.cache import cached
from app.config import settings
from app.schemas import Paper


def search(query: str, limit: int = 3) -> list[Paper]:
    if not settings.tavily_api_key:
        return []
    body = {"query": query, "max_results": limit, "search_depth": "basic"}

    def fetch():
        response = httpx.post(
            "https://api.tavily.com/search",
            json=body,
            timeout=30,
            headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
        )
        response.raise_for_status()
        return response.json()["results"]

    return [
        Paper(
            title=r["title"],
            abstract=r.get("content") or "",
            url=r["url"],
            source="tavily",
            kind="web",
        )
        for r in cached("tavily", body, fetch)
    ]
