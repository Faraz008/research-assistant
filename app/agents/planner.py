from pydantic import BaseModel, Field, field_validator

from app.providers.llm import ask

SYSTEM = (
    "You plan computer science literature reviews. Sub-questions must not overlap. "
    "Search queries are 2 to 8 keywords, not sentences. Reply in JSON."
)


class Plan(BaseModel):
    sub_questions: list[str] = Field(min_length=3, max_length=5)
    search_queries: list[str] = Field(min_length=2, max_length=3)

    @field_validator("search_queries")
    @classmethod
    def short_and_unique(cls, queries):
        cleaned = [" ".join(q.split()) for q in queries]
        if any(not 2 <= len(q.split()) <= 8 for q in cleaned):
            raise ValueError("each query needs 2 to 8 words")
        if len({q.lower() for q in cleaned}) != len(cleaned):
            raise ValueError("queries must be different")
        return cleaned


def plan(question: str) -> Plan:
    return ask(SYSTEM, question, Plan)
