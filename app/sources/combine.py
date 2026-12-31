import re
from datetime import date

from app.schemas import Paper
from app.sources import arxiv, openalex, semantic, tavily
from app.text import keywords

SOURCES = (openalex, arxiv, semantic, tavily)
TRUST = {"openalex": 1.0, "semanticscholar": 1.0, "arxiv": 0.8, "tavily": 0.4}


def identifiers(paper: Paper) -> set[str]:
    ids = {"t:" + re.sub(r"[^a-z0-9]", "", paper.title.lower())}
    if paper.doi:
        ids.add("d:" + paper.doi.lower().removeprefix("https://doi.org/"))
    if paper.url:
        ids.add("u:" + paper.url.lower().split("://")[-1].rstrip("/"))
    return ids


def dedupe(papers: list[Paper]) -> list[Paper]:
    unique: list[tuple[set, Paper]] = []
    for paper in papers:
        if not paper.abstract or not paper.url:
            continue
        ids = identifiers(paper)
        match = next((entry for entry in unique if entry[0] & ids), None)
        if match:
            match[0].update(ids)
            match[1].pdf_url = match[1].pdf_url or paper.pdf_url
        else:
            unique.append((ids, paper.model_copy()))
    return [paper for _, paper in unique]


def score(paper: Paper, wanted: set[str]) -> float:
    """0.6 relevance + 0.2 recency + 0.2 source trust."""
    found = wanted & keywords(f"{paper.title} {paper.abstract}")
    relevance = len(found) / max(len(wanted), 1)
    recency = max(0.0, 1 - (date.today().year - paper.year) / 10) if paper.year else 0.3
    return round(0.6 * relevance + 0.2 * recency + 0.2 * TRUST.get(paper.source, 0.5), 3)


def search_all(
    queries: list[str],
    limit: int = 8,
    question: str = "",
    exclude=(),
) -> list[Paper]:
    found = []

    for query in queries:
        for source in SOURCES:
            try:
                found.extend(source.search(query))
            except (TimeoutError, ConnectionError, ValueError) as error:
                print(f"Skipped {source.__name__}: {type(error).__name__}")

    wanted = keywords(" ".join([question, *queries]))
    excluded_urls = set(exclude)

    papers = [paper for paper in dedupe(found) if paper.url not in excluded_urls]

    for paper in papers:
        paper.score = score(paper, wanted)

    return sorted(
        papers,
        key=lambda paper: paper.score,
        reverse=True,
    )[:limit]
