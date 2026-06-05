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
