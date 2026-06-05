# Foundation & File Ingestion Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stand up the Alte server + `alte` CLI so a user can upload a `.txt`/`.md`/`.pdf`/`.docx` file and have it extracted, chunked, embedded, and stored — then list sources and their status.

**Architecture:** Python FastAPI server with sync SQLAlchemy 2.0 over Postgres + pgvector. File upload creates a `source` row and runs an in-process ingest pipeline (extract → chunk → embed → store) via FastAPI background tasks, tracked in an `ingest_jobs` table. A thin Typer-based `alte` CLI talks to the server over HTTP with a single-user bearer token. This plan is Phases 1–2 of [the MVP spec](../../spec.md); retrieval, chat, audio, and deletion are later plans.

**Tech Stack:** Python 3.12, `uv`, FastAPI, Uvicorn, SQLAlchemy 2.0 (sync, `psycopg` v3), Alembic, `pgvector`, `pydantic` v2 + `pydantic-settings`, `google-genai` (Gemini), `pypdf`, `python-docx`, Typer + httpx (CLI), pytest. Postgres+pgvector via Docker Compose.

**Conventions used throughout this plan:**
- All commands run from the repo root unless stated otherwise.
- Run Python tooling through `uv run ...` (e.g. `uv run pytest`).
- Embedding dimension is fixed at **768** (Gemini `text-embedding-004`). Changing the embedding model to a different dimension requires a new migration; this is noted where relevant.

---

## File Structure

```
alte/
  pyproject.toml                      # deps + console script `alte`
  docker-compose.yml                  # postgres+pgvector
  .env.example                        # documented env vars
  alembic.ini
  migrations/
    env.py
    versions/                         # generated migration files
  src/
    alte_server/
      __init__.py
      config.py                       # pydantic-settings Settings
      db.py                           # engine + session
      models.py                       # SQLAlchemy ORM models
      schemas.py                      # pydantic request/response models
      auth.py                         # bearer-token dependency
      app.py                          # FastAPI app + routes wiring
      routes/
        __init__.py
        ingest.py                     # POST /ingest/file
        sources.py                    # GET /sources
      services/
        __init__.py
        extraction.py                 # text extraction per file type
        chunking.py                   # text -> chunks
        gemini.py                     # Gemini provider (embed())
        ingest.py                     # pipeline: extract->chunk->embed->store
    alte_cli/
      __init__.py
      config.py                       # CLI config resolution
      client.py                       # httpx client wrapper
      main.py                         # Typer app, entry point `alte`
  tests/
    conftest.py                       # fixtures: db, client, fakes
    server/
      test_config.py
      test_models.py
      test_extraction.py
      test_chunking.py
      test_gemini.py
      test_ingest_pipeline.py
      test_route_ingest.py
      test_route_sources.py
      test_auth.py
    cli/
      test_cli_ingest.py
      test_cli_sources.py
```

Each service file has one responsibility and a small interface, so it can be tested with fakes and reused by later plans (retrieval, audio).

---

## Task 1: Repo scaffold, tooling, and Postgres+pgvector

**Files:**
- Create: `pyproject.toml`, `docker-compose.yml`, `.env.example`, `src/alte_server/__init__.py`, `src/alte_cli/__init__.py`, `tests/__init__.py`

- [ ] **Step 1: Create `pyproject.toml`**

```toml
[project]
name = "alte"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.30",
    "sqlalchemy>=2.0",
    "psycopg[binary]>=3.2",
    "alembic>=1.13",
    "pgvector>=0.3",
    "pydantic>=2.7",
    "pydantic-settings>=2.3",
    "google-genai>=0.3",
    "pypdf>=4.2",
    "python-docx>=1.1",
    "python-multipart>=0.0.9",
    "typer>=0.12",
    "httpx>=0.27",
]

[project.scripts]
alte = "alte_cli.main:app"

[dependency-groups]
dev = ["pytest>=8.2"]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["src/alte_server", "src/alte_cli"]

[tool.pytest.ini_options]
pythonpath = ["src"]
testpaths = ["tests"]
```

- [ ] **Step 2: Create `docker-compose.yml`**

```yaml
services:
  db:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_USER: alte
      POSTGRES_PASSWORD: alte
      POSTGRES_DB: alte
    ports:
      - "5432:5432"
    volumes:
      - alte_pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U alte"]
      interval: 5s
      timeout: 3s
      retries: 10

volumes:
  alte_pgdata:
```

- [ ] **Step 3: Create `.env.example`**

```bash
DATABASE_URL=postgresql+psycopg://alte:alte@localhost:5432/alte
ALTE_TOKEN=dev-token-change-me
GEMINI_API_KEY=
GEMINI_MODEL=gemini-3-flash-preview
GEMINI_EMBEDDING_MODEL=text-embedding-004
GEMINI_TRANSCRIBE_MODEL=gemini-3-flash-preview
ARTIFACT_STORAGE_DIR=./data/artifacts
MAX_UPLOAD_MB=50
CHUNK_TARGET_TOKENS=700
CHUNK_OVERLAP_TOKENS=100
EMBED_DIM=768
```

- [ ] **Step 4: Create empty package markers**

Create `src/alte_server/__init__.py`, `src/alte_cli/__init__.py`, and `tests/__init__.py` as empty files.

- [ ] **Step 5: Install and bring up the database**

Run:
```bash
uv sync
docker compose up -d
docker compose ps
```
Expected: `uv sync` resolves and installs deps; `docker compose ps` shows the `db` service `healthy`.

- [ ] **Step 6: Smoke-test pgvector is available**

Run:
```bash
docker compose exec db psql -U alte -d alte -c "CREATE EXTENSION IF NOT EXISTS vector; SELECT '[1,2,3]'::vector;"
```
Expected: prints the vector `[1,2,3]` with no error.

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml docker-compose.yml .env.example src/alte_server/__init__.py src/alte_cli/__init__.py tests/__init__.py uv.lock
git commit -m "chore: scaffold project, deps, and pgvector compose"
```

---

## Task 2: Configuration (`Settings`)

**Files:**
- Create: `src/alte_server/config.py`
- Test: `tests/server/test_config.py`

- [ ] **Step 1: Write the failing test**

```python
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/server/test_config.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alte_server.config'`.

- [ ] **Step 3: Write minimal implementation**

```python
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
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/server/test_config.py -v`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/alte_server/config.py tests/server/test_config.py
git commit -m "feat: server settings via pydantic-settings"
```

---

## Task 3: Database models and engine

**Files:**
- Create: `src/alte_server/db.py`, `src/alte_server/models.py`
- Test: `tests/server/test_models.py`, `tests/conftest.py`

- [ ] **Step 1: Create the DB engine/session module**

```python
# src/alte_server/db.py
from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from alte_server.config import get_settings

_engine = None
_SessionLocal = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(get_settings().database_url, future=True)
        _SessionLocal = sessionmaker(bind=_engine, class_=Session, expire_on_commit=False)
    return _engine


def get_sessionmaker():
    get_engine()
    return _SessionLocal


def get_session() -> Iterator[Session]:
    with get_sessionmaker()() as session:
        yield session
```

- [ ] **Step 2: Write the models**

```python
# src/alte_server/models.py
import uuid
from datetime import datetime, timezone

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    DateTime, ForeignKey, Integer, String, Text, func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from alte_server.config import get_settings


def _uuid() -> str:
    return uuid.uuid4().hex


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Source(Base):
    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    type: Mapped[str] = mapped_column(String, nullable=False)          # audio|file|text
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    mime_type: Mapped[str | None] = mapped_column(String, nullable=True)
    original_filename: Mapped[str | None] = mapped_column(String, nullable=True)
    artifact_path: Mapped[str | None] = mapped_column(String, nullable=True)
    origin: Mapped[str] = mapped_column(String, nullable=False, default="desktop")  # desktop|drive
    drive_file_id: Mapped[str | None] = mapped_column(String, nullable=True, unique=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    content_hash: Mapped[str] = mapped_column(String, nullable=False)
    token_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    page_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    extra: Mapped[dict | None] = mapped_column("metadata", JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    source: Mapped["Source"] = relationship(back_populates="chunks")
    embedding: Mapped["Embedding | None"] = relationship(
        back_populates="chunk", cascade="all, delete-orphan", uselist=False
    )


class Embedding(Base):
    __tablename__ = "embeddings"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    chunk_id: Mapped[str] = mapped_column(
        ForeignKey("chunks.id", ondelete="CASCADE"), nullable=False
    )
    model: Mapped[str] = mapped_column(String, nullable=False)
    dimensions: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        Vector(get_settings().embed_dim), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    chunk: Mapped["Chunk"] = relationship(back_populates="embedding")


class IngestJob(Base):
    __tablename__ = "ingest_jobs"

    id: Mapped[str] = mapped_column(String, primary_key=True, default=_uuid)
    source_id: Mapped[str] = mapped_column(
        ForeignKey("sources.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String, nullable=False, default="pending")
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now
    )
```

(Note: the `func` and `DateTime`-server-default imports are kept minimal — `func` is imported for future use in later plans; if your linter rejects the unused import, remove `func` from the import line.)

- [ ] **Step 3: Write the conftest with a real test database**

```python
# tests/conftest.py
import os

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

os.environ.setdefault(
    "DATABASE_URL", "postgresql+psycopg://alte:alte@localhost:5432/alte_test"
)
os.environ.setdefault("ALTE_TOKEN", "test-token")
os.environ.setdefault("GEMINI_API_KEY", "test-key")
os.environ.setdefault("ARTIFACT_STORAGE_DIR", "./data/test-artifacts")

from alte_server.models import Base  # noqa: E402


@pytest.fixture(scope="session")
def engine():
    admin = create_engine(
        "postgresql+psycopg://alte:alte@localhost:5432/postgres",
        future=True, isolation_level="AUTOCOMMIT",
    )
    with admin.connect() as conn:
        conn.execute(text("DROP DATABASE IF EXISTS alte_test"))
        conn.execute(text("CREATE DATABASE alte_test"))
    admin.dispose()

    eng = create_engine(os.environ["DATABASE_URL"], future=True)
    with eng.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        conn.commit()
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture
def db(engine):
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    session = SessionLocal()
    # clean slate per test
    for tbl in reversed(Base.metadata.sorted_tables):
        session.execute(tbl.delete())
    session.commit()
    yield session
    session.close()
```

- [ ] **Step 4: Write the failing model test**

```python
# tests/server/test_models.py
from alte_server.models import Chunk, Embedding, Source


def test_source_chunk_embedding_roundtrip(db):
    src = Source(type="file", title="Note", status="ready", origin="desktop")
    db.add(src)
    db.flush()

    chunk = Chunk(
        source_id=src.id, chunk_index=0, content="hello world",
        content_hash="abc", token_count=2,
    )
    db.add(chunk)
    db.flush()

    emb = Embedding(
        chunk_id=chunk.id, model="text-embedding-004",
        dimensions=768, embedding=[0.0] * 768,
    )
    db.add(emb)
    db.commit()

    loaded = db.get(Source, src.id)
    assert loaded.chunks[0].content == "hello world"
    assert loaded.chunks[0].embedding.dimensions == 768
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/server/test_models.py -v`
Expected: PASS. (If it errors that the test DB is unreachable, ensure `docker compose up -d` is running.)

- [ ] **Step 6: Commit**

```bash
git add src/alte_server/db.py src/alte_server/models.py tests/conftest.py tests/server/test_models.py
git commit -m "feat: ORM models + test database fixtures"
```

---

## Task 4: Alembic migrations

**Files:**
- Create: `alembic.ini`, `migrations/env.py`, `migrations/versions/` (generated)

- [ ] **Step 1: Initialize Alembic**

Run:
```bash
uv run alembic init -t generic migrations
```
Expected: creates `alembic.ini` and `migrations/`.

- [ ] **Step 2: Point `alembic.ini` at env-driven URL**

In `alembic.ini`, set the line `sqlalchemy.url =` to empty (URL comes from env):
```ini
sqlalchemy.url =
```

- [ ] **Step 3: Wire `migrations/env.py` to our metadata and settings**

Replace the body of `migrations/env.py` with:
```python
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool, text

from alte_server.config import get_settings
from alte_server.models import Base

config = context.config
config.set_main_option("sqlalchemy.url", get_settings().database_url)
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata)
        with context.begin_transaction():
            context.run_migrations()


run_migrations_online()
```

- [ ] **Step 4: Generate the initial migration**

Run (against the dev DB):
```bash
set -a && source .env && set +a
uv run alembic revision --autogenerate -m "initial schema"
```
Expected: a new file under `migrations/versions/` containing `create_table('sources' ...)`, `chunks`, `embeddings`, `ingest_jobs`. Confirm the `embeddings.embedding` column uses `Vector(768)`.

- [ ] **Step 5: Apply the migration**

Run:
```bash
uv run alembic upgrade head
docker compose exec db psql -U alte -d alte -c "\dt"
```
Expected: lists `sources`, `chunks`, `embeddings`, `ingest_jobs`, `alembic_version`.

- [ ] **Step 6: Commit**

```bash
git add alembic.ini migrations
git commit -m "feat: alembic initial schema migration"
```

---

## Task 5: Text extraction service

**Files:**
- Create: `src/alte_server/services/__init__.py`, `src/alte_server/services/extraction.py`
- Test: `tests/server/test_extraction.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/server/test_extraction.py
from pathlib import Path

import pytest
from docx import Document
from pypdf import PdfWriter

from alte_server.services.extraction import ExtractionError, extract_text


def test_extract_txt(tmp_path: Path):
    p = tmp_path / "note.txt"
    p.write_text("plain text body")
    assert extract_text(str(p), "text/plain") == "plain text body"


def test_extract_md(tmp_path: Path):
    p = tmp_path / "note.md"
    p.write_text("# Title\n\nbody")
    assert "body" in extract_text(str(p), "text/markdown")


def test_extract_docx(tmp_path: Path):
    p = tmp_path / "note.docx"
    doc = Document()
    doc.add_paragraph("first para")
    doc.add_paragraph("second para")
    doc.save(str(p))
    out = extract_text(str(p), None)
    assert "first para" in out and "second para" in out


def test_extract_pdf(tmp_path: Path):
    p = tmp_path / "note.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=200, height=200)
    with open(p, "wb") as f:
        writer.write(f)
    # blank page extracts to empty string, but must not raise
    assert extract_text(str(p), "application/pdf") == ""


def test_unsupported_extension(tmp_path: Path):
    p = tmp_path / "note.xyz"
    p.write_text("x")
    with pytest.raises(ExtractionError):
        extract_text(str(p), None)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/server/test_extraction.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alte_server.services.extraction'`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/alte_server/services/extraction.py
from pathlib import Path


class ExtractionError(Exception):
    pass


def _extract_txt(path: str) -> str:
    return Path(path).read_text(encoding="utf-8", errors="replace").strip()


def _extract_pdf(path: str) -> str:
    from pypdf import PdfReader

    reader = PdfReader(path)
    parts = [(page.extract_text() or "") for page in reader.pages]
    return "\n\n".join(p.strip() for p in parts if p.strip()).strip()


def _extract_docx(path: str) -> str:
    from docx import Document

    doc = Document(path)
    return "\n\n".join(p.text for p in doc.paragraphs if p.text.strip()).strip()


def extract_text(path: str, mime_type: str | None) -> str:
    ext = Path(path).suffix.lower()
    if ext in {".txt", ".md", ".markdown"}:
        return _extract_txt(path)
    if ext == ".pdf":
        return _extract_pdf(path)
    if ext == ".docx":
        return _extract_docx(path)
    raise ExtractionError(f"Unsupported file type: {ext or mime_type or 'unknown'}")
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/server/test_extraction.py -v`
Expected: PASS (5 tests).

- [ ] **Step 5: Commit**

```bash
git add src/alte_server/services/__init__.py src/alte_server/services/extraction.py tests/server/test_extraction.py
git commit -m "feat: text extraction for txt/md/pdf/docx"
```

---

## Task 6: Chunking service

**Files:**
- Create: `src/alte_server/services/chunking.py`
- Test: `tests/server/test_chunking.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/server/test_chunking.py
from alte_server.services.chunking import chunk_text


def test_short_text_one_chunk():
    chunks = chunk_text("a short note", target_tokens=700, overlap_tokens=100)
    assert len(chunks) == 1
    assert chunks[0] == "a short note"


def test_long_text_splits_with_overlap():
    words = " ".join(f"w{i}" for i in range(2000))
    chunks = chunk_text(words, target_tokens=100, overlap_tokens=20)
    assert len(chunks) > 1
    # overlap: last words of chunk 0 reappear at start of chunk 1
    tail = chunks[0].split()[-20:]
    head = chunks[1].split()[:20]
    assert tail == head


def test_empty_text_returns_empty_list():
    assert chunk_text("", target_tokens=700, overlap_tokens=100) == []
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/server/test_chunking.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/alte_server/services/chunking.py
"""Word-approximation chunker.

Tokens are approximated as whitespace-delimited words. This is deliberately
simple for the MVP; a token-accurate chunker can replace this later without
changing the interface.
"""


def chunk_text(text: str, target_tokens: int, overlap_tokens: int) -> list[str]:
    words = text.split()
    if not words:
        return []
    if overlap_tokens >= target_tokens:
        overlap_tokens = target_tokens - 1

    step = target_tokens - overlap_tokens
    chunks: list[str] = []
    start = 0
    while start < len(words):
        window = words[start : start + target_tokens]
        chunks.append(" ".join(window))
        if start + target_tokens >= len(words):
            break
        start += step
    return chunks
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/server/test_chunking.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add src/alte_server/services/chunking.py tests/server/test_chunking.py
git commit -m "feat: word-approximation text chunker"
```

---

## Task 7: Gemini provider (embeddings)

**Files:**
- Create: `src/alte_server/services/gemini.py`
- Test: `tests/server/test_gemini.py`

This task defines the provider **interface** and a real Gemini-backed implementation, plus an injectable fake used by later tests. Only `embed()` is needed in this plan; `transcribe()` and `chat()` arrive in later plans.

- [ ] **Step 1: Write the failing test**

```python
# tests/server/test_gemini.py
from alte_server.services.gemini import EmbeddingProvider, FakeEmbeddingProvider


def test_fake_provider_is_embedding_provider():
    fake = FakeEmbeddingProvider(dim=768)
    assert isinstance(fake, EmbeddingProvider)


def test_fake_provider_returns_one_vector_per_text():
    fake = FakeEmbeddingProvider(dim=768)
    vectors = fake.embed(["a", "b", "c"])
    assert len(vectors) == 3
    assert all(len(v) == 768 for v in vectors)


def test_fake_provider_is_deterministic():
    fake = FakeEmbeddingProvider(dim=8)
    assert fake.embed(["hello"]) == fake.embed(["hello"])
    assert fake.embed(["hello"]) != fake.embed(["world"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/server/test_gemini.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/alte_server/services/gemini.py
import hashlib
from typing import Protocol, runtime_checkable


@runtime_checkable
class EmbeddingProvider(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]:
        ...


class FakeEmbeddingProvider:
    """Deterministic, network-free embeddings for tests."""

    def __init__(self, dim: int = 768):
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        out = []
        for t in texts:
            digest = hashlib.sha256(t.encode("utf-8")).digest()
            vec = [digest[i % len(digest)] / 255.0 for i in range(self.dim)]
            out.append(vec)
        return out


class GeminiEmbeddingProvider:
    """Real Gemini embeddings via google-genai."""

    def __init__(self, api_key: str, model: str, dim: int = 768):
        from google import genai

        self._client = genai.Client(api_key=api_key)
        self._model = model
        self.dim = dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        resp = self._client.models.embed_content(model=self._model, contents=texts)
        return [list(e.values) for e in resp.embeddings]
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/server/test_gemini.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add src/alte_server/services/gemini.py tests/server/test_gemini.py
git commit -m "feat: embedding provider interface + Gemini/fake impls"
```

---

## Task 8: Ingest pipeline service

**Files:**
- Create: `src/alte_server/services/ingest.py`
- Test: `tests/server/test_ingest_pipeline.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/server/test_ingest_pipeline.py
from pathlib import Path

from alte_server.models import Source
from alte_server.services.gemini import FakeEmbeddingProvider
from alte_server.services.ingest import run_ingest


def _make_source(db, path: str) -> Source:
    src = Source(
        type="file", title="Note", status="pending", origin="desktop",
        original_filename="note.txt", artifact_path=path, mime_type="text/plain",
    )
    db.add(src)
    db.commit()
    return src


def test_run_ingest_creates_chunks_and_embeddings(db, tmp_path: Path):
    p = tmp_path / "note.txt"
    p.write_text(" ".join(f"w{i}" for i in range(50)))
    src = _make_source(db, str(p))

    run_ingest(
        db, source_id=src.id, embedder=FakeEmbeddingProvider(dim=768),
        embedding_model="fake", target_tokens=20, overlap_tokens=5,
    )

    db.refresh(src)
    assert src.status == "ready"
    assert len(src.chunks) >= 2
    for chunk in src.chunks:
        assert chunk.embedding is not None
        assert chunk.embedding.dimensions == 768


def test_run_ingest_marks_failed_on_bad_file(db, tmp_path: Path):
    src = _make_source(db, str(tmp_path / "missing.txt"))
    run_ingest(
        db, source_id=src.id, embedder=FakeEmbeddingProvider(dim=768),
        embedding_model="fake", target_tokens=20, overlap_tokens=5,
    )
    db.refresh(src)
    assert src.status == "failed"
    assert src.error_message
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/server/test_ingest_pipeline.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/alte_server/services/ingest.py
import hashlib

from sqlalchemy.orm import Session

from alte_server.models import Chunk, Embedding, Source
from alte_server.services.chunking import chunk_text
from alte_server.services.extraction import extract_text
from alte_server.services.gemini import EmbeddingProvider


def run_ingest(
    db: Session,
    *,
    source_id: str,
    embedder: EmbeddingProvider,
    embedding_model: str,
    target_tokens: int,
    overlap_tokens: int,
) -> None:
    source = db.get(Source, source_id)
    if source is None:
        return
    source.status = "processing"
    db.commit()

    try:
        text = extract_text(source.artifact_path, source.mime_type)
        pieces = chunk_text(text, target_tokens, overlap_tokens)
        if not pieces:
            source.status = "ready"
            db.commit()
            return

        vectors = embedder.embed(pieces)
        for index, (content, vector) in enumerate(zip(pieces, vectors)):
            chunk = Chunk(
                source_id=source.id,
                chunk_index=index,
                content=content,
                content_hash=hashlib.sha256(content.encode("utf-8")).hexdigest(),
                token_count=len(content.split()),
            )
            db.add(chunk)
            db.flush()
            db.add(
                Embedding(
                    chunk_id=chunk.id,
                    model=embedding_model,
                    dimensions=len(vector),
                    embedding=vector,
                )
            )
        source.status = "ready"
        source.error_message = None
        db.commit()
    except Exception as exc:  # noqa: BLE001 - record any failure on the source
        db.rollback()
        source = db.get(Source, source_id)
        source.status = "failed"
        source.error_message = str(exc)
        db.commit()
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/server/test_ingest_pipeline.py -v`
Expected: PASS (2 tests).

- [ ] **Step 5: Commit**

```bash
git add src/alte_server/services/ingest.py tests/server/test_ingest_pipeline.py
git commit -m "feat: ingest pipeline extract->chunk->embed->store"
```

---

## Task 9: Auth dependency

**Files:**
- Create: `src/alte_server/auth.py`
- Test: `tests/server/test_auth.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/server/test_auth.py
import pytest
from fastapi import HTTPException

from alte_server.auth import require_token


def test_require_token_accepts_valid(monkeypatch):
    monkeypatch.setattr("alte_server.auth._expected_token", lambda: "secret")
    assert require_token("Bearer secret") is None


def test_require_token_rejects_missing(monkeypatch):
    monkeypatch.setattr("alte_server.auth._expected_token", lambda: "secret")
    with pytest.raises(HTTPException) as exc:
        require_token(None)
    assert exc.value.status_code == 401


def test_require_token_rejects_wrong(monkeypatch):
    monkeypatch.setattr("alte_server.auth._expected_token", lambda: "secret")
    with pytest.raises(HTTPException) as exc:
        require_token("Bearer nope")
    assert exc.value.status_code == 401
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/server/test_auth.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Write minimal implementation**

```python
# src/alte_server/auth.py
import secrets

from fastapi import Header, HTTPException

from alte_server.config import get_settings


def _expected_token() -> str:
    return get_settings().alte_token


def require_token(authorization: str | None = Header(default=None)) -> None:
    expected = _expected_token()
    prefix = "Bearer "
    if not authorization or not authorization.startswith(prefix):
        raise HTTPException(status_code=401, detail="Missing bearer token")
    provided = authorization[len(prefix):]
    if not secrets.compare_digest(provided, expected):
        raise HTTPException(status_code=401, detail="Invalid token")
    return None
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/server/test_auth.py -v`
Expected: PASS (3 tests).

- [ ] **Step 5: Commit**

```bash
git add src/alte_server/auth.py tests/server/test_auth.py
git commit -m "feat: bearer-token auth dependency"
```

---

## Task 10: Schemas + FastAPI app + `/ingest/file`

**Files:**
- Create: `src/alte_server/schemas.py`, `src/alte_server/app.py`, `src/alte_server/routes/__init__.py`, `src/alte_server/routes/ingest.py`
- Test: `tests/server/test_route_ingest.py`

- [ ] **Step 1: Write the schemas**

```python
# src/alte_server/schemas.py
from pydantic import BaseModel


class IngestResponse(BaseModel):
    source_id: str
    status: str


class SourceOut(BaseModel):
    id: str
    type: str
    title: str | None
    status: str
    original_filename: str | None
    origin: str
    chunk_count: int
    error_message: str | None
    created_at: str
```

- [ ] **Step 2: Write the ingest route**

```python
# src/alte_server/routes/ingest.py
import os
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile

from alte_server.auth import require_token
from alte_server.config import get_settings
from alte_server.db import get_sessionmaker
from alte_server.models import IngestJob, Source
from alte_server.schemas import IngestResponse
from alte_server.services.gemini import GeminiEmbeddingProvider
from alte_server.services.ingest import run_ingest

router = APIRouter(dependencies=[Depends(require_token)])


def _process_source(source_id: str) -> None:
    settings = get_settings()
    embedder = GeminiEmbeddingProvider(
        api_key=settings.gemini_api_key,
        model=settings.gemini_embedding_model,
        dim=settings.embed_dim,
    )
    SessionLocal = get_sessionmaker()
    with SessionLocal() as db:
        run_ingest(
            db,
            source_id=source_id,
            embedder=embedder,
            embedding_model=settings.gemini_embedding_model,
            target_tokens=settings.chunk_target_tokens,
            overlap_tokens=settings.chunk_overlap_tokens,
        )


@router.post("/ingest/file", response_model=IngestResponse)
def ingest_file(
    background: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
) -> IngestResponse:
    settings = get_settings()
    storage = Path(settings.artifact_storage_dir)
    storage.mkdir(parents=True, exist_ok=True)
    dest = storage / f"{uuid.uuid4().hex}{Path(file.filename or '').suffix}"
    with open(dest, "wb") as f:
        f.write(file.file.read())

    SessionLocal = get_sessionmaker()
    with SessionLocal() as db:
        source = Source(
            type="file",
            title=title or file.filename,
            status="pending",
            mime_type=file.content_type,
            original_filename=file.filename,
            artifact_path=str(dest),
            origin="desktop",
        )
        db.add(source)
        db.flush()
        db.add(IngestJob(source_id=source.id, status="pending"))
        db.commit()
        source_id = source.id

    background.add_task(_process_source, source_id)
    return IngestResponse(source_id=source_id, status="pending")
```

- [ ] **Step 3: Write the app wiring**

```python
# src/alte_server/routes/__init__.py
```
(empty file)

```python
# src/alte_server/app.py
from fastapi import FastAPI

from alte_server.routes import ingest

app = FastAPI(title="Alte")
app.include_router(ingest.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
```

- [ ] **Step 4: Write the failing route test**

```python
# tests/server/test_route_ingest.py
import alte_server.routes.ingest as ingest_route
from fastapi.testclient import TestClient

from alte_server.app import app
from alte_server.services.gemini import FakeEmbeddingProvider


def test_ingest_file_requires_auth():
    client = TestClient(app)
    resp = client.post("/ingest/file", files={"file": ("n.txt", b"hi", "text/plain")})
    assert resp.status_code == 401


def test_ingest_file_processes_to_ready(monkeypatch, engine):
    # use the fake embedder + test DB session inside the background task
    from sqlalchemy.orm import sessionmaker

    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(ingest_route, "get_sessionmaker", lambda: SessionLocal)

    def fake_process(source_id):
        from alte_server.services.ingest import run_ingest
        with SessionLocal() as db:
            run_ingest(
                db, source_id=source_id, embedder=FakeEmbeddingProvider(768),
                embedding_model="fake", target_tokens=20, overlap_tokens=5,
            )

    monkeypatch.setattr(ingest_route, "_process_source", fake_process)

    client = TestClient(app)
    resp = client.post(
        "/ingest/file",
        headers={"Authorization": "Bearer test-token"},
        files={"file": ("note.txt", b"alpha beta gamma delta", "text/plain")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "pending"

    # background task ran synchronously in TestClient context
    with SessionLocal() as db:
        from alte_server.models import Source
        src = db.get(Source, body["source_id"])
        assert src.status == "ready"
        assert len(src.chunks) >= 1
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/server/test_route_ingest.py -v`
Expected: PASS (2 tests). TestClient executes `BackgroundTasks` synchronously after the response, so the source reaches `ready`.

- [ ] **Step 6: Commit**

```bash
git add src/alte_server/schemas.py src/alte_server/app.py src/alte_server/routes/__init__.py src/alte_server/routes/ingest.py tests/server/test_route_ingest.py
git commit -m "feat: POST /ingest/file with background processing"
```

---

## Task 11: `GET /sources`

**Files:**
- Create: `src/alte_server/routes/sources.py`
- Modify: `src/alte_server/app.py`
- Test: `tests/server/test_route_sources.py`

- [ ] **Step 1: Write the failing test**

```python
# tests/server/test_route_sources.py
from fastapi.testclient import TestClient

import alte_server.routes.sources as sources_route
from alte_server.app import app
from alte_server.models import Chunk, Source


def test_sources_requires_auth():
    client = TestClient(app)
    assert client.get("/sources").status_code == 401


def test_sources_lists_with_chunk_count(monkeypatch, engine, db):
    from sqlalchemy.orm import sessionmaker
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(sources_route, "get_sessionmaker", lambda: SessionLocal)

    src = Source(type="file", title="N", status="ready", origin="desktop")
    db.add(src)
    db.flush()
    db.add(Chunk(source_id=src.id, chunk_index=0, content="x", content_hash="h"))
    db.commit()

    client = TestClient(app)
    resp = client.get("/sources", headers={"Authorization": "Bearer test-token"})
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 1
    assert rows[0]["chunk_count"] == 1
    assert rows[0]["title"] == "N"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/server/test_route_sources.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'alte_server.routes.sources'`.

- [ ] **Step 3: Write the route**

```python
# src/alte_server/routes/sources.py
from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from alte_server.auth import require_token
from alte_server.db import get_sessionmaker
from alte_server.models import Chunk, Source
from alte_server.schemas import SourceOut

router = APIRouter(dependencies=[Depends(require_token)])


@router.get("/sources", response_model=list[SourceOut])
def list_sources() -> list[SourceOut]:
    SessionLocal = get_sessionmaker()
    with SessionLocal() as db:
        counts = dict(
            db.execute(
                select(Chunk.source_id, func.count(Chunk.id)).group_by(Chunk.source_id)
            ).all()
        )
        sources = db.execute(select(Source).order_by(Source.created_at.desc())).scalars().all()
        return [
            SourceOut(
                id=s.id, type=s.type, title=s.title, status=s.status,
                original_filename=s.original_filename, origin=s.origin,
                chunk_count=counts.get(s.id, 0), error_message=s.error_message,
                created_at=s.created_at.isoformat(),
            )
            for s in sources
        ]
```

- [ ] **Step 4: Wire the router into the app**

In `src/alte_server/app.py`, modify the imports and registration:
```python
from alte_server.routes import ingest, sources
```
and add below the ingest include:
```python
app.include_router(sources.router)
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/server/test_route_sources.py -v`
Expected: PASS (2 tests).

- [ ] **Step 6: Commit**

```bash
git add src/alte_server/routes/sources.py src/alte_server/app.py tests/server/test_route_sources.py
git commit -m "feat: GET /sources with chunk counts"
```

---

## Task 12: CLI — config, client, `ingest file`, `sources`

**Files:**
- Create: `src/alte_cli/config.py`, `src/alte_cli/client.py`, `src/alte_cli/main.py`
- Test: `tests/cli/test_cli_ingest.py`, `tests/cli/test_cli_sources.py`

- [ ] **Step 1: Write the CLI config module**

```python
# src/alte_cli/config.py
import os
import tomllib
from pathlib import Path


def _config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))
    return Path(base) / "alte" / "config.toml"


def load_config() -> dict:
    server = os.environ.get("ALTE_SERVER_URL")
    token = os.environ.get("ALTE_TOKEN")
    path = _config_path()
    if path.exists():
        data = tomllib.loads(path.read_text())
        server = server or data.get("server_url")
        token = token or data.get("token")
    if not server or not token:
        raise RuntimeError(
            "Missing config: set ALTE_SERVER_URL and ALTE_TOKEN, "
            f"or create {path} with server_url and token."
        )
    return {"server_url": server.rstrip("/"), "token": token}
```

- [ ] **Step 2: Write the HTTP client wrapper**

```python
# src/alte_cli/client.py
from pathlib import Path

import httpx

from alte_cli.config import load_config


class AlteClient:
    def __init__(self, config: dict | None = None):
        cfg = config or load_config()
        self._base = cfg["server_url"]
        self._headers = {"Authorization": f"Bearer {cfg['token']}"}

    def ingest_file(self, path: str, title: str | None = None) -> dict:
        p = Path(path)
        data = {"title": title} if title else {}
        with open(p, "rb") as f:
            resp = httpx.post(
                f"{self._base}/ingest/file",
                headers=self._headers,
                files={"file": (p.name, f)},
                data=data,
                timeout=60,
            )
        resp.raise_for_status()
        return resp.json()

    def list_sources(self) -> list[dict]:
        resp = httpx.get(f"{self._base}/sources", headers=self._headers, timeout=30)
        resp.raise_for_status()
        return resp.json()
```

- [ ] **Step 3: Write the Typer app**

```python
# src/alte_cli/main.py
import typer

from alte_cli.client import AlteClient

app = typer.Typer(help="Alte CLI")
ingest_app = typer.Typer(help="Ingest sources")
app.add_typer(ingest_app, name="ingest")


@ingest_app.command("file")
def ingest_file(path: str, title: str = typer.Option(None, "--title")):
    """Upload a file to the brain."""
    result = AlteClient().ingest_file(path, title)
    typer.echo(f"{result['source_id']}  {result['status']}")


@app.command("sources")
def sources():
    """List sources and their status."""
    rows = AlteClient().list_sources()
    if not rows:
        typer.echo("(no sources)")
        return
    for r in rows:
        typer.echo(
            f"{r['id']}  {r['status']:<10} {r['type']:<5} "
            f"chunks={r['chunk_count']:<4} {r['title'] or r['original_filename'] or ''}"
        )


if __name__ == "__main__":
    app()
```

- [ ] **Step 4: Write the failing CLI tests**

```python
# tests/cli/test_cli_ingest.py
from typer.testing import CliRunner

import alte_cli.main as cli
from alte_cli.main import app

runner = CliRunner()


def test_ingest_file_prints_id_and_status(monkeypatch, tmp_path):
    p = tmp_path / "n.txt"
    p.write_text("hi")

    class FakeClient:
        def __init__(self, *a, **k): ...
        def ingest_file(self, path, title=None):
            return {"source_id": "src_1", "status": "pending"}

    monkeypatch.setattr(cli, "AlteClient", FakeClient)
    result = runner.invoke(app, ["ingest", "file", str(p)])
    assert result.exit_code == 0
    assert "src_1" in result.stdout
    assert "pending" in result.stdout
```

```python
# tests/cli/test_cli_sources.py
from typer.testing import CliRunner

import alte_cli.main as cli
from alte_cli.main import app

runner = CliRunner()


def test_sources_lists_rows(monkeypatch):
    class FakeClient:
        def __init__(self, *a, **k): ...
        def list_sources(self):
            return [{
                "id": "src_1", "status": "ready", "type": "file",
                "chunk_count": 3, "title": "Note", "original_filename": "note.txt",
            }]

    monkeypatch.setattr(cli, "AlteClient", FakeClient)
    result = runner.invoke(app, ["sources"])
    assert result.exit_code == 0
    assert "src_1" in result.stdout
    assert "ready" in result.stdout
    assert "Note" in result.stdout


def test_sources_empty(monkeypatch):
    class FakeClient:
        def __init__(self, *a, **k): ...
        def list_sources(self):
            return []

    monkeypatch.setattr(cli, "AlteClient", FakeClient)
    result = runner.invoke(app, ["sources"])
    assert result.exit_code == 0
    assert "(no sources)" in result.stdout
```

- [ ] **Step 5: Run tests to verify they fail**

Run: `uv run pytest tests/cli -v`
Expected: FAIL with `ModuleNotFoundError` until Steps 1–3 files exist; once they do, re-run.

- [ ] **Step 6: Run tests to verify they pass**

Run: `uv run pytest tests/cli -v`
Expected: PASS (3 tests).

- [ ] **Step 7: Commit**

```bash
git add src/alte_cli/config.py src/alte_cli/client.py src/alte_cli/main.py tests/cli
git commit -m "feat: alte CLI with ingest file + sources"
```

---

## Task 13: End-to-end smoke test (manual)

**Files:** none (manual verification)

- [ ] **Step 1: Start the server with a real Gemini key**

Run:
```bash
set -a && source .env && set +a   # ensure GEMINI_API_KEY is set
uv run uvicorn alte_server.app:app --host 127.0.0.1 --port 8000
```
Expected: server starts; `GET http://127.0.0.1:8000/health` returns `{"status":"ok"}`.

- [ ] **Step 2: Configure the CLI in a second shell**

Run:
```bash
export ALTE_SERVER_URL=http://127.0.0.1:8000
export ALTE_TOKEN=dev-token-change-me   # must match .env ALTE_TOKEN
```

- [ ] **Step 3: Ingest a Markdown file and list sources**

Run:
```bash
printf '# Demo\n\nAlte stores files and answers questions.' > /tmp/demo.md
uv run alte ingest file /tmp/demo.md --title "Demo note"
sleep 3
uv run alte sources
```
Expected: ingest prints a `source_id` + `pending`; after a few seconds, `alte sources` shows that source as `ready` with `chunks>=1`.

- [ ] **Step 4: Verify embeddings landed in Postgres**

Run:
```bash
docker compose exec db psql -U alte -d alte -c "SELECT count(*) FROM embeddings;"
```
Expected: count `>= 1`.

- [ ] **Step 5: Commit a short runbook note (optional)**

```bash
git add -A
git commit -m "docs: phase 1-2 verified end-to-end" --allow-empty
```

---

## Self-Review Notes (addressed)

- **Spec coverage (Phases 1–2):** scaffold + compose (Task 1), config/env (Task 2), models + migrations (Tasks 3–4), extraction txt/md/pdf/docx (Task 5), chunking (Task 6), embeddings provider (Task 7), pipeline + status (Task 8), auth (Task 9), `POST /ingest/file` (Task 10), `GET /sources` with chunk counts (Task 11), CLI `ingest file` + `sources` (Task 12), E2E (Task 13). Keyword `tsv` column, hybrid search, chat, audio, Drive watcher, and deletion are intentionally **out of scope for this plan** (later plans).
- **Type consistency:** `run_ingest(db, *, source_id, embedder, embedding_model, target_tokens, overlap_tokens)` is called identically in Tasks 8, 10, 11 tests. `EmbeddingProvider.embed(texts) -> list[list[float]]` consistent in Tasks 7, 8. `IngestResponse{source_id,status}` and `SourceOut{...,chunk_count,...}` consistent across routes and CLI.
- **No placeholders:** every code step contains complete code; commands include expected output.

---

## Deferred To Later Plans

- **Plan 2 — Retrieval & Chat:** add `tsv` keyword column + index, hybrid retrieval, score-blend rerank, `POST /search` + `alte search`, `POST /chat` + `alte ask`, `conversations`/`messages`/`retrieval_runs`/`retrieval_results`, Gemini `chat()`.
- **Plan 3 — Audio:** Gemini `transcribe()`, desktop `alte record` (ffmpeg/arecord/sox) + `POST /ingest/audio`, Drive watcher + `/alte-inbox` ingestion, Go recorder binary for the Pixel 9.
- **Plan 4 — Deletion & cleanup:** `DELETE /sources/{id}` purging relational rows, vectors, retrieval results, and artifacts; `alte source rm`.
