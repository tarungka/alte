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
