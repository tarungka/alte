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
