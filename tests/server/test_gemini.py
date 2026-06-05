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
