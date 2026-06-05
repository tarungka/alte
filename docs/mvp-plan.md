# MVP Plan: Audio And File Memory Brain

This plan describes the first buildable version of the LLM brain. The MVP captures audio and files, stores them as searchable memory, and retrieves relevant context during chat.

## Model Choice

The app should use Gemini as the primary LLM provider.

Use an environment-configured model name:

```text
GEMINI_MODEL=gemini-3-flash-preview
```

As of the current planning pass, the official Gemini docs show Flash model IDs such as `gemini-3-flash-preview`, `gemini-2.5-flash`, and `gemini-2.5-flash-lite`. I could not verify an official `gemini-3.5-flash` model ID. If Google exposes a `gemini-3.5-flash` model ID, the app should support it by changing only `GEMINI_MODEL`.

For embeddings, keep this separately configurable:

```text
GEMINI_EMBEDDING_MODEL=<embedding-model-id>
```

The LLM model and embedding model should not be coupled.

## MVP Outcome

The MVP should support this full loop:

```text
record audio or upload file
-> store original artifact
-> extract text
-> chunk text
-> embed chunks
-> store chunks and metadata
-> ask a question
-> retrieve relevant chunks
-> answer with citations
-> inspect retrieved context
```

## User Stories

1. As a user, I can record audio in the browser and save it into the brain.
2. As a user, I can upload files such as PDFs, Markdown, text, and documents.
3. As a user, I can see whether ingestion succeeded or failed.
4. As a user, I can ask questions about captured audio and uploaded files.
5. As a user, I can see citations for answers.
6. As a user, I can inspect which chunks were retrieved.
7. As a user, I can delete sources and remove their chunks from retrieval.

## Recommended Stack

Backend:

- Python
- FastAPI
- Postgres
- `pgvector`
- SQLAlchemy or SQLModel
- Alembic migrations
- Background worker with Celery, RQ, or a lightweight async job table

Frontend:

- React or Next.js
- Browser audio recording through `MediaRecorder`
- File upload UI
- Chat UI
- Source and retrieval debug views

Storage:

- Local filesystem for MVP artifacts
- Postgres for metadata, chunks, embeddings, and retrieval logs

LLM:

- Gemini for chat and structured extraction
- Gemini or another embedding provider for embeddings, behind a local embedding service abstraction

## Functional Scope

### In Scope

- Browser audio capture
- Audio file upload
- File upload
- Audio transcription or text extraction
- PDF/text/Markdown extraction
- Chunking
- Embedding
- Vector search
- Keyword search if simple to add with Postgres full-text search
- Chat over stored memory
- Citations
- Source deletion
- Basic ingestion status
- Retrieval debug output

### Out Of Scope For MVP

- Multi-user permissions
- Real-time bidirectional voice chat
- Mobile app
- Complex agent automation
- Cross-source contradiction detection
- Automatic long-term memory writeback
- External app integrations
- Advanced graph memory

## Architecture

```text
frontend
  audio recorder
  file uploader
  chat
  sources
  retrieval debug

backend API
  /ingest/audio
  /ingest/file
  /sources
  /chat
  /search
  /retrieval-runs

worker
  parse/transcribe
  chunk
  embed
  persist

postgres
  sources
  artifacts
  chunks
  embeddings
  conversations
  messages
  retrieval_runs
  retrieval_results

filesystem
  original uploaded files
  recorded audio blobs
```

## Data Flow

### Audio Capture

```text
browser MediaRecorder
-> audio blob
-> POST /ingest/audio
-> save original audio artifact
-> create source record
-> enqueue ingestion job
-> transcribe audio
-> chunk transcript
-> embed chunks
-> mark source as ready
```

The transcript should preserve timestamps if the transcription provider supports them.

Useful audio metadata:

- Duration
- MIME type
- Original filename if uploaded
- Recorded timestamp
- Transcript language
- Segment timestamps

### File Capture

```text
file upload
-> POST /ingest/file
-> save original file
-> create source record
-> enqueue ingestion job
-> extract text
-> chunk text
-> embed chunks
-> mark source as ready
```

Supported MVP file types:

- `.txt`
- `.md`
- `.pdf`
- `.docx` if extraction is easy to add
- Audio formats supported by the transcription provider

## Retrieval Flow

```text
POST /chat
-> save user message
-> rewrite query if needed
-> retrieve vector candidates
-> retrieve keyword candidates
-> merge and dedupe candidates
-> rerank candidates
-> assemble context packet
-> call Gemini
-> save assistant message
-> save retrieval run
-> return answer and citations
```

The response should include:

```json
{
  "answer": "string",
  "citations": [
    {
      "source_id": "string",
      "title": "string",
      "chunk_id": "string",
      "page": 1,
      "timestamp_start": null,
      "timestamp_end": null
    }
  ],
  "retrieval_run_id": "string"
}
```

## Database Sketch

### `sources`

Represents a user-provided knowledge source.

Fields:

- `id`
- `type`: `audio`, `file`, `text`
- `title`
- `status`: `pending`, `processing`, `ready`, `failed`, `deleted`
- `mime_type`
- `original_filename`
- `artifact_path`
- `created_at`
- `updated_at`
- `error_message`

### `chunks`

Represents searchable text units.

Fields:

- `id`
- `source_id`
- `chunk_index`
- `content`
- `content_hash`
- `token_count`
- `page_number`
- `timestamp_start`
- `timestamp_end`
- `metadata`
- `created_at`

### `embeddings`

Stores vector embeddings.

Fields:

- `id`
- `chunk_id`
- `model`
- `dimensions`
- `embedding vector`
- `created_at`

### `conversations`

Fields:

- `id`
- `title`
- `created_at`
- `updated_at`

### `messages`

Fields:

- `id`
- `conversation_id`
- `role`
- `content`
- `model`
- `created_at`

### `retrieval_runs`

Fields:

- `id`
- `conversation_id`
- `message_id`
- `query`
- `rewritten_query`
- `model`
- `created_at`
- `latency_ms`

### `retrieval_results`

Fields:

- `id`
- `retrieval_run_id`
- `chunk_id`
- `rank`
- `score`
- `retrieval_method`: `vector`, `keyword`, `metadata`, `rerank`

## API Plan

### Ingestion

```text
POST /ingest/audio
POST /ingest/file
GET  /sources
GET  /sources/:id
DELETE /sources/:id
```

Audio and file ingestion should return immediately with a `source_id`; the worker should process the source asynchronously.

Example response:

```json
{
  "source_id": "src_123",
  "status": "pending"
}
```

### Chat And Search

```text
POST /chat
POST /search
GET  /retrieval-runs/:id
```

`POST /search` should return raw retrieved chunks for debugging.

`POST /chat` should return an answer, citations, and a retrieval run ID.

## Frontend Plan

Main screens:

- Chat
- Capture
- Sources
- Retrieval Debug

### Capture Screen

Controls:

- Record audio
- Stop recording
- Upload audio
- Upload file
- Source title input
- Ingestion status list

### Chat Screen

Elements:

- Conversation messages
- Input box
- Citation list
- Toggle to show retrieved chunks

### Sources Screen

Elements:

- Source table
- Status
- Type
- Created date
- Chunk count
- Delete action

### Retrieval Debug Screen

Elements:

- Query
- Rewritten query
- Retrieved chunks
- Scores
- Source metadata
- Final context packet

## Implementation Phases

### Phase 1: Project Scaffold

- Create backend app.
- Create frontend app.
- Add Docker Compose for Postgres with `pgvector`.
- Add environment configuration.
- Add Gemini client wrapper.
- Add database migrations.

Exit criteria:

- Backend starts.
- Frontend starts.
- Database connects.
- Gemini client can make a basic text call.

### Phase 2: File Ingestion

- Implement `POST /ingest/file`.
- Store uploaded files locally.
- Add source records.
- Extract text from `.txt`, `.md`, and `.pdf`.
- Chunk extracted text.
- Generate embeddings.
- Store chunks and embeddings.
- Show source status in UI.

Exit criteria:

- Upload a file.
- Source becomes `ready`.
- Chunks and embeddings exist in Postgres.

### Phase 3: Audio Ingestion

- Add browser audio recording.
- Implement `POST /ingest/audio`.
- Store audio artifact.
- Add transcription step.
- Chunk transcript.
- Embed transcript chunks.
- Preserve timestamps if available.

Exit criteria:

- Record audio in the browser.
- Ingest transcript.
- Retrieve transcript chunks.

### Phase 4: Retrieval

- Implement vector search.
- Add keyword search with Postgres full-text search if feasible.
- Merge and dedupe results.
- Add basic reranking or score blending.
- Add `POST /search`.
- Add retrieval run logging.

Exit criteria:

- Search returns relevant chunks from files and audio.
- Retrieval debug data is visible.

### Phase 5: Chat With Citations

- Implement `POST /chat`.
- Retrieve context.
- Call Gemini with grounded context.
- Return answer with citations.
- Save conversation and messages.

Exit criteria:

- Ask a question about uploaded material.
- Receive a grounded answer.
- Citations point to source chunks.

### Phase 6: Deletion And Cleanup

- Implement source deletion.
- Delete or tombstone source records.
- Remove chunks and embeddings from retrieval.
- Delete local artifacts or mark them for cleanup.

Exit criteria:

- Deleted source no longer appears in retrieval.

## Prompting Strategy

The chat prompt should make grounding explicit:

```text
You are answering using retrieved context from the user's memory.
Use only the provided context for factual claims about stored sources.
If the answer is not present in the context, say that the memory does not contain enough information.
Always cite the source IDs provided in the context.
```

The context packet should be structured:

```text
<context>
  <chunk id="..." source_id="..." title="..." page="...">
    ...
  </chunk>
</context>
```

## Environment Variables

```text
DATABASE_URL=postgresql://...
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3-flash-preview
GEMINI_EMBEDDING_MODEL=...
ARTIFACT_STORAGE_DIR=./data/artifacts
MAX_UPLOAD_MB=50
CHUNK_TARGET_TOKENS=700
CHUNK_OVERLAP_TOKENS=100
```

## Testing Plan

Backend tests:

- Text chunking
- File extraction
- Source lifecycle
- Embedding persistence
- Vector search
- Source deletion
- Chat citation formatting

Frontend tests:

- Upload file flow
- Record audio flow
- Source status rendering
- Chat answer rendering
- Citation rendering

Manual MVP test script:

1. Upload a short Markdown note.
2. Upload a PDF.
3. Record a 30 second audio note.
4. Wait for all sources to become ready.
5. Ask one question answered by each source.
6. Ask one question not present in memory.
7. Confirm citations are shown.
8. Delete one source.
9. Confirm deleted content no longer appears.

## Key Risks

- Audio transcription cost and latency may dominate ingestion time.
- Browser audio formats may vary by platform.
- PDF extraction quality may be inconsistent.
- Poor chunking will reduce retrieval quality.
- Pure vector search will miss exact terms, so keyword search should be added early.
- Gemini model IDs may change; all model names must stay configurable.
- Deletion must remove content from both relational and vector retrieval paths.

## First Build Recommendation

Start with file ingestion before audio. It proves the storage, chunking, embedding, retrieval, and citation path with fewer moving parts.

Then add audio capture as a second ingestion source that feeds the same chunking and retrieval pipeline.
