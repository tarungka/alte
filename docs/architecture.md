# LLM Brain Architecture

This document captures the initial implementation direction for building a personal or project "brain" using LLMs, retrieval augmented generation, and a vector database.

## Goal

Build a system that can ingest knowledge, retrieve the right context, reason over it with an LLM, and optionally write back durable memories.

The system should behave less like a loose chatbot and more like a memory-backed assistant:

- It can answer questions using stored context.
- It can cite where information came from.
- It can distinguish raw sources from derived summaries.
- It can preserve important decisions, preferences, and project facts.
- It can forget or delete information reliably.
- It can expose retrieval/debug traces so quality can be improved.

## Core Layers

The system has four main layers:

1. Memory ingestion
2. Memory storage
3. Reasoning and retrieval
4. Agent and tool execution

## 1. Memory Ingestion

The ingestion layer converts external knowledge into searchable memory.

Example sources:

- Markdown notes
- Plain text files
- PDFs
- Web pages
- Chat transcripts
- Code repositories
- Project documents
- Task systems
- User-written observations

The ingestion flow should be:

```text
source
-> parser
-> chunker
-> metadata extractor
-> embedding generator
-> vector store
-> relational metadata store
```

Metadata is as important as embeddings. Every ingested chunk should preserve enough context to filter, rank, cite, and delete it later.

Useful metadata fields:

- `source_id`
- `source_type`
- `source_uri`
- `title`
- `author`
- `created_at`
- `updated_at`
- `ingested_at`
- `document_type`
- `topic`
- `entities`
- `project`
- `permissions`
- `confidence`
- `version`
- `chunk_index`
- `parent_document_id`

### Chunking Strategy

Avoid one-size-fits-all chunking. Different source types should use different chunkers.

Initial chunking rules:

- Markdown/text: split by headings, then paragraphs.
- PDFs: preserve page numbers and chunk with page-aware metadata.
- Conversations: preserve session, speaker, thread, and timestamp.
- Code: later use file, class, and function-aware chunking.

Chunking should optimize for retrieval quality, not just token size. A chunk should be large enough to be meaningful and small enough to fit cleanly into an LLM context window with citations.

## 2. Memory Stores

Do not rely on a vector database alone. The system should use multiple storage layers for different jobs.

Recommended MVP stack:

- Postgres for canonical records.
- `pgvector` for embeddings.
- Filesystem or object storage for raw documents.
- Optional Redis queue for background ingestion jobs.

This keeps the MVP simple while still allowing production-shaped behavior.

### Why Postgres + pgvector First

Postgres with `pgvector` is a good default for the first version because:

- It keeps relational metadata and vectors close together.
- It reduces operational complexity.
- It supports filtering by metadata alongside similarity search.
- It is easy to migrate away from later if retrieval scale requires it.

Dedicated vector stores like Qdrant, Weaviate, or Milvus can be considered later if scale, latency, filtering, or operational needs justify the move.

### Storage Types

The system should distinguish between these memory types:

- Raw memory: original ingested content.
- Derived memory: summaries, extracted facts, and conclusions.
- User profile memory: preferences and durable facts about the user.
- Project memory: goals, architecture, decisions, open questions, and plans.
- Episodic memory: conversation history and previous outcomes.

Keeping these categories separate helps prevent accidental over-trust in generated summaries and makes deletion policies easier to enforce.

## 3. Retrieval And Reasoning

The LLM should not directly receive the entire memory store. It should plan retrieval, inspect relevant context, and answer with grounded citations.

Recommended query flow:

```text
user question
-> intent classifier
-> query rewrite
-> metadata filter selection
-> hybrid retrieval
-> reranking
-> context assembly
-> answer generation with citations
-> optional memory writeback
```

The model or orchestration layer should decide:

- Does this question need memory?
- Which sources are trusted?
- Should the query be rewritten?
- Are metadata filters needed?
- Is the retrieved context sufficient?
- Should the assistant ask a clarifying question?
- Should the interaction create or update a durable memory?

### Hybrid Retrieval

Use hybrid retrieval instead of pure vector search.

Pure vector search often misses exact names, dates, IDs, function names, error strings, and technical terms. Hybrid retrieval improves recall by combining semantic and lexical search.

Candidate generation should combine:

```text
top_k_vector(query_embedding)
+ top_k_keyword(full_text_query)
+ metadata-filtered matches
```

Then candidates should be reranked before context is sent to the LLM.

Possible reranking approaches:

- LLM-based reranking for small candidate sets.
- Cross-encoder reranking for higher quality.
- Lightweight score blending for the MVP.

### Context Assembly

The context assembler should build an answer packet from retrieved chunks.

It should include:

- Chunk text
- Source title
- Source URI
- Page number or section when available
- Timestamp when available
- Relevance score
- Memory type
- Trust level

The final LLM prompt should instruct the model to answer only from the provided context when a grounded answer is required, and to call out missing or conflicting evidence.

## 4. Agent And Tool Layer

Once memory and retrieval work, the system can safely add agent behavior.

Initial tools:

- Search memory
- Ingest document
- List sources
- Read source
- Save memory
- Update memory
- Delete memory
- Summarize source
- Extract decisions
- Extract tasks

Later tools:

- Create project plans
- Draft messages
- Compare decisions over time
- Detect contradictions
- Track open questions
- Maintain recurring project context
- Periodically summarize and compact old memories

Agent actions should be logged. Any tool that changes durable state should have clear authorization rules.

## Memory Write Policy

The system should not silently write every interaction into permanent memory.

Suggested policy:

```text
auto-save:
  low-risk interaction metadata

suggest-save:
  preferences, decisions, stable facts, project goals

manual-save:
  sensitive facts, ambiguous claims, high-impact decisions

never-save:
  secrets, credentials, private data unless explicitly requested
```

Memory writes should preserve provenance:

- Who created it
- When it was created
- What source or conversation produced it
- Whether it was user-authored or model-derived
- Whether it supersedes an older memory

## MVP Scope

The first version should focus on a small but complete loop:

1. Add documents or text.
2. Parse and chunk content.
3. Embed chunks.
4. Store raw content, metadata, and embeddings.
5. Ask questions against stored memory.
6. Retrieve with hybrid search.
7. Return answers with citations.
8. Show retrieved chunks for debugging.
9. Save explicit memories.
10. Delete sources and memories.

Avoid adding complex autonomous behavior before retrieval quality is observable.

## Suggested Repository Shape

If this repo remains greenfield, a practical structure would be:

```text
backend/
  api/
    chat/
    ingest/
    memories/
    search/
  db/
    migrations/
    schema/
  services/
    embeddings/
    ingestion/
    llm/
    reranking/
    retrieval/
  workers/
    ingest_worker/

frontend/
  app/
    chat/
    memories/
    sources/
  components/
  lib/

docs/
  architecture.md
  data-model.md
  retrieval.md
  ingestion.md
  roadmap.md
```

## Data Model Sketch

Core tables:

- `sources`
- `documents`
- `chunks`
- `embeddings`
- `memories`
- `memory_links`
- `conversations`
- `messages`
- `retrieval_runs`
- `retrieval_results`

Example responsibilities:

- `sources`: where data came from.
- `documents`: parsed source artifacts.
- `chunks`: searchable text units.
- `embeddings`: vector representation for chunks or memories.
- `memories`: durable user, project, or derived facts.
- `memory_links`: relationships between memories, documents, and chunks.
- `retrieval_runs`: query-time debug/audit logs.
- `retrieval_results`: chunks selected during retrieval.

## API Sketch

Possible first endpoints:

```text
POST /ingest/text
POST /ingest/file
GET  /sources
GET  /sources/:id
DELETE /sources/:id

POST /search
POST /chat

GET  /memories
POST /memories
PATCH /memories/:id
DELETE /memories/:id

GET /retrieval-runs/:id
```

The `/chat` endpoint should return both the final answer and debug metadata:

```json
{
  "answer": "string",
  "citations": [],
  "retrieval_run_id": "string",
  "used_chunks": [],
  "memory_write_suggestion": null
}
```

## Frontend MVP

The first UI should be a usable workbench, not a landing page.

Primary views:

- Chat
- Sources
- Memories
- Retrieval debug view

The chat view should show:

- User question
- Assistant answer
- Citations
- Retrieved chunks
- Whether memory was used
- Suggested memory writes

The sources view should show:

- Uploaded/ingested sources
- Ingestion status
- Chunk count
- Last ingested time
- Delete action

The memories view should show:

- Durable memories
- Memory type
- Source/provenance
- Last updated time
- Edit/delete controls

## Evaluation

Retrieval quality should be measured early.

Useful eval cases:

- Exact fact lookup
- Question requiring multiple chunks
- Question with no answer in memory
- Question with conflicting sources
- Question requiring recent source preference
- Keyword-heavy technical query
- Semantic paraphrase query

Track:

- Whether the correct source was retrieved
- Whether the correct chunk was selected
- Whether the answer was faithful to context
- Whether citations were accurate
- Latency
- Token usage

## Risks

Main implementation risks:

- Poor chunking lowers retrieval quality.
- Weak metadata makes filtering and deletion hard.
- Generated summaries may drift from raw sources.
- Silent memory writes can pollute the brain.
- Contradictory memories need explicit handling.
- Pure vector retrieval can miss exact terms.
- Lack of retrieval observability makes quality hard to improve.
- Deletion must remove raw documents, chunks, embeddings, and derived memories where appropriate.

## Initial Roadmap

Phase 1: MVP memory loop

- Set up backend service.
- Add Postgres + `pgvector`.
- Implement text ingestion.
- Implement chunking.
- Implement embeddings.
- Implement vector search.
- Add basic chat endpoint with citations.

Phase 2: Better retrieval

- Add keyword search.
- Add metadata filters.
- Add reranking.
- Add retrieval debug logs.
- Add eval fixtures.

Phase 3: Memory management

- Add explicit memory save/update/delete.
- Add memory types.
- Add provenance.
- Add memory write suggestions.
- Add contradiction detection.

Phase 4: Product surface

- Add chat UI.
- Add source browser.
- Add memory browser.
- Add retrieval debug view.

Phase 5: Agent behavior

- Add safe tool execution.
- Add project summaries.
- Add decision extraction.
- Add periodic memory compaction.
- Add task extraction.

## Open Decisions

- Backend language: Python or TypeScript.
- LLM provider abstraction shape.
- Embedding model choice.
- Initial frontend framework.
- Whether to use Postgres full-text search or an external keyword engine.
- Whether derived memories should be created automatically or only by approval.
- How strict source permissions need to be in the first version.
- Whether this is a single-user local brain or multi-user collaborative system.

## Recommended Starting Point

Start with a Python FastAPI backend, Postgres with `pgvector`, and a minimal React or Next.js frontend.

Build the ingestion, retrieval, citation, and deletion path before adding autonomous agent behavior. The first milestone should prove that the brain can reliably answer questions from a small corpus and show exactly why it answered that way.
