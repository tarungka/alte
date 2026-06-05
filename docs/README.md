# Alte Brain Docs

This directory contains planning and architecture notes for building an LLM-powered brain with RAG and vector search.

## Documents

- [Architecture](architecture.md): system design, retrieval flow, memory model, MVP scope, risks, and roadmap.
- [MVP Plan](mvp-plan.md): implementation plan for audio capture, file ingestion, storage, retrieval, and Gemini-backed chat.

## Current Direction

The recommended starting point is:

- Python FastAPI backend
- Postgres with `pgvector`
- Hybrid retrieval using vector search, keyword search, and metadata filters
- Explicit memory management with provenance and deletion support
- Minimal frontend with chat, sources, memories, and retrieval debug views

The first milestone should prove the full memory loop:

```text
ingest source
-> chunk
-> embed
-> retrieve
-> answer with citations
-> inspect retrieval
-> save or delete memory
```
