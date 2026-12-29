from functools import lru_cache

from openai import OpenAI

from app.config import settings


@lru_cache
def client():
    return OpenAI(
        api_key=settings.groq_api_key,
        base_url="https://api.groq.com/openai/v1",
        timeout=30.0,
        max_retries=0,
    )


def call(system: str, prompt: str, schema: dict):
    response = client().chat.completions.create(
        model=settings.groq_model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "out",
                "schema": schema,
            },
        },
    )

    usage = response.usage
    text = response.choices[0].message.content

    return (
        text,
        usage.prompt_tokens,
        usage.completion_tokens,
    )
