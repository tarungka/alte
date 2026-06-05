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
