from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    gemini_api_key: str = ""
    groq_api_key: str = ""
    openalex_api_key: str = ""
    tavily_api_key: str = ""
    semantic_scholar_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    groq_model: str = "openai/gpt-oss-120b"
    llm_provider: str = "gemini"
    cache_mode: str = "auto"  # auto, replay or live
    cache_dir: str = ".cache"
    database_url: str = "postgresql://research:research@localhost:5433/research"


settings = Settings()
