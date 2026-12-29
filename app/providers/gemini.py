from functools import lru_cache

from google import genai
from google.genai import types

from app.config import settings


@lru_cache
def client():
    return genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(
            timeout=30_000,
        ),
    )


def call(system: str, prompt: str, schema: dict):
    response = client().models.generate_content(
        model=settings.gemini_model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema,
        ),
    )

    usage = response.usage_metadata

    return (
        response.text,
        usage.prompt_token_count,
        usage.candidates_token_count,
    )
