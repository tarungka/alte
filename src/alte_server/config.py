# src/alte_server/config.py
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    alte_token: str
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3-flash-preview"
    gemini_embedding_model: str = "text-embedding-004"
    gemini_transcribe_model: str = "gemini-3-flash-preview"
    artifact_storage_dir: str = "./data/artifacts"
    max_upload_mb: int = 50
    chunk_target_tokens: int = 700
    chunk_overlap_tokens: int = 100
    embed_dim: int = 768


@lru_cache
def get_settings() -> Settings:
    return Settings()
