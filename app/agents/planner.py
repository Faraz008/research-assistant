from pydantic import BaseModel, Field

from app.providers.llm import ask


class Plan(BaseModel):
    sub_questions: list[str] = Field(min_length=3, max_length=5)
    search_queries: list[str] = Field(
        min_length=2, max_length=3, description="Keyword queries of 2 to 5 words"
    )


def plan(question: str) -> Plan:
    return ask("You plan computer science literature reviews. Reply in JSON.", question, Plan)
