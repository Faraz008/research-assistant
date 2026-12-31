from pydantic import BaseModel


class Paper(BaseModel):
    title: str
    abstract: str
    year: int | None = None
    url: str
    doi: str | None = None
    source: str
    pdf_url: str | None = None
    kind: str = "paper"  # paper or web
    score: float = 0.0
