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
