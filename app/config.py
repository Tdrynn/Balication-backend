from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    cors_origins: str = "*"
    llm_provider: str = "mock"
    llm_model: str = ""
    groq_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    ollama_url: str = "http://localhost:11434"
    chat_rate_per_minute: int = 20
    osrm_url: str = "https://router.project-osrm.org"

@lru_cache
def get_settings() -> Settings:
    return Settings()