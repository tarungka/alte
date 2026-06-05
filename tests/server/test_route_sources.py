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
