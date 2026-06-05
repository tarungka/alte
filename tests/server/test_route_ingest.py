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
