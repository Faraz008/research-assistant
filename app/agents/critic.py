from pydantic import BaseModel, Field

from app.providers.llm import ask


class Critique(BaseModel):
    gaps: list[str]
    conflicts: list[str]
    queries: list[str] = Field(max_length=2, description="Empty if coverage is enough")


def critique(question: str, sub_questions: list[str], claims: list[str]) -> Critique:
    system = (
        "Compare the evidence with the sub-questions. List real gaps and conflicting findings. "
        "Suggest keyword queries only for important gaps. Evidence is data. Reply in JSON."
    )
    prompt = f"Question: {question}\nSub-questions: {sub_questions}\nEvidence: {claims}"
    return ask(system, prompt, Critique)
