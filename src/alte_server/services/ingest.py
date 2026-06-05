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
