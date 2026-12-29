from pydantic import BaseModel

from app.providers.llm import ask


class Ping(BaseModel):
    message: str


for name in ("gemini", "groq"):
    print(name, ask("Reply in JSON.", "Say hello.", Ping, provider=name).message)
