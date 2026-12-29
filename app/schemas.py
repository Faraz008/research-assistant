from pydantic import BaseModel


class Paper(BaseModel):
    title: str
    abstract: str
    year: int | None = None
    url: str
    doi: str | None = None
    source: str
