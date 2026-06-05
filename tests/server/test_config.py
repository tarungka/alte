# tests/server/test_config.py
from alte_server.config import Settings


def test_settings_load_from_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://u:p@localhost/db")
    monkeypatch.setenv("ALTE_TOKEN", "secret")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    s = Settings()
    assert s.database_url.startswith("postgresql+psycopg://")
    assert s.alte_token == "secret"
    assert s.embed_dim == 768
    assert s.chunk_target_tokens == 700
