import time

import feedparser
import httpx

from app.cache import cached
from app.schemas import Paper


def search(query: str, limit: int = 4) -> list[Paper]:
    terms = " AND ".join(f"all:{word}" for word in query.split()[:5])
    params = {"search_query": terms, "max_results": limit, "sortBy": "relevance"}

    def fetch():
        time.sleep(3)  # arXiv asks clients to go slowly
        response = httpx.get(
            "https://export.arxiv.org/api/query",
            params=params,
            timeout=30,
            follow_redirects=True,
        )
        response.raise_for_status()
        return [
            {
                "title": " ".join(e.title.split()),
                "abstract": " ".join(e.summary.split()),
                "year": int(e.published[:4]),
                "url": e.link,
                "source": "arxiv",
            }
            for e in feedparser.parse(response.text).entries
        ]

    return [
        Paper(**item, pdf_url=item["url"].replace("/abs/", "/pdf/"))
        for item in cached("arxiv", params, fetch)
    ]
