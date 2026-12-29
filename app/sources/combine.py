import re

from app.schemas import Paper
from app.sources import arxiv, openalex


def dedupe(papers: list[Paper]) -> list[Paper]:
    seen, unique = set(), []

    for paper in papers:
        key = re.sub(r"[^a-z0-9]", "", paper.title.lower())

        if key not in seen and paper.abstract:
            seen.add(key)
            unique.append(paper)

    return unique


def search_all(queries: list[str], limit: int = 8) -> list[Paper]:
    batches = []

    for query in queries:
        for source in (openalex, arxiv):
            try:
                batches.append(source.search(query))
            except (ConnectionError, TimeoutError) as error:
                print(f"Skipped {source.__name__}: {type(error).__name__}")

    mixed = [batch[i] for i in range(4) for batch in batches if i < len(batch)]

    return dedupe(mixed)[:limit]
