"""Pengaturan aplikasi, dibaca dari environment / file .env."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Supabase (Project Settings -> API)
    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str  # RAHASIA: hanya di server, jangan masuk ke aplikasi

    # Asal yang diizinkan (relevan jika ada klien web). Pisahkan dengan koma, atau "*".
    cors_origins: str = "*"

    # Chatbot: mock (tanpa AI, berbasis pencarian) | groq | claude | gemini | ollama
    llm_provider: str = "mock"
    llm_model: str = ""  # kosong = model bawaan tiap penyedia (lihat services/llm.py)
    groq_api_key: str = ""
    anthropic_api_key: str = ""
    gemini_api_key: str = ""
    ollama_url: str = "http://localhost:11434"
    chat_rate_per_minute: int = 20
    # Mesin rute untuk jarak di itinerary. Server demo publik hanya untuk pemakaian ringan.
    osrm_url: str = "https://router.project-osrm.org"


@lru_cache
def get_settings() -> Settings:
    return Settings()