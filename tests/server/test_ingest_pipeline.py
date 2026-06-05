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
