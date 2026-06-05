# Alte MVP Spec: CLI Brain With Drive-Inbox Audio

> Status: **draft for review**. This is the implementation spec for the Alte MVP.
> It supersedes the frontend direction in [architecture.md](architecture.md) and
> [mvp-plan.md](mvp-plan.md) and builds on
> [client-architecture.md](client-architecture.md). The server design from those
> docs is retained; the frontend is replaced by command-line clients, and phone
> audio flows through a Google Drive inbox.

## 1. Goal And Scope

Build a personal, single-user "brain": ingest files and audio, retrieve relevant
context with hybrid search, answer questions with citations, and expose the
retrieval trace for debugging. Sources can be deleted cleanly.

There is **no web or GUI frontend**. Clients are command-line:

- **Desktop** (Linux, macOS): one Python CLI, `alte`.
- **Phone** (Pixel 9): a small Go recorder binary running in Termux that uploads
  audio to a Google Drive inbox folder. The server watches that folder.

### In Scope

- File ingestion: `.txt`, `.md`, `.pdf`, `.docx`.
- Audio ingestion: desktop live capture (direct upload) and phone capture (via
  Drive inbox), both transcribed server-side by Gemini.
- Chunking, embedding, storage of chunks + vectors + metadata.
- Hybrid retrieval (vector + keyword + metadata) with score-blend rerank.
- Chat with grounded answers and citations.
- Retrieval debug (`search`, `run`).
- Source deletion that purges relational rows, vectors, and artifacts.

### Out Of Scope (MVP)

Multi-user/permissions, real-time voice chat, on-phone transcription/chunking,
autonomous agent tools, contradiction detection, automatic memory writeback,
a GUI. (Derived/durable "memories" from the original docs are deferred; the MVP
covers the source → retrieval → answer loop only.)

## 2. Architecture

```mermaid
flowchart TD
    subgraph Phone["Pixel 9 (Termux)"]
        REC["Go recorder<br/>termux-microphone-record"]
    end
    REC -->|"upload audio (Drive API)"| GD["Google Drive<br/>/alte-inbox folder"]

    subgraph Desktop["Linux / macOS"]
        CLI["Python CLI: alte<br/>ingest / record / ask / search / sources"]
    end

    subgraph Server["Server (home/desktop box, Docker)"]
        API["FastAPI routes"]
        DW["Drive watcher<br/>(poll inbox)"]
        W["Ingest worker"]
        G["Gemini provider<br/>transcribe / embed / chat"]
        DB[("Postgres + pgvector")]
        FS[["Filesystem<br/>artifacts"]]

        DW -->|"pull new file"| GD
        DW -->|"create source + enqueue"| W
        CLI -->|"HTTPS + bearer (Tailscale)"| API
        API -->|"save artifact"| FS
        API -->|"create source + enqueue"| W
        DW --> FS
        W -->|"transcribe audio"| G
        W -->|"extract text + chunk"| W
        W -->|"embed chunks"| G
        W -->|"store chunks + vectors"| DB
        API -->|"retrieve"| DB
        API -->|"chat"| G
    end

    API -->|"answer + citations + run_id"| CLI
```

Two ingestion entry points converge on the same worker pipeline:

- **Desktop** → `alte` → FastAPI (`/ingest/*`) over Tailscale.
- **Phone** → Drive inbox → Drive watcher → same worker.

Everything after "create source + enqueue" is identical regardless of entry
point: transcribe (if audio) → extract text → chunk → embed → persist → mark
`ready`.

## 3. Components

### 3.1 Server (Python, FastAPI)

- **API layer** — request validation, auth, artifact save, source CRUD, chat,
  search. Returns immediately for ingestion (worker processes async).
- **Ingest worker** — async job consumer. Pipeline:
  `transcribe? → extract text → chunk → embed → store`. Updates source status
  (`pending → processing → ready | failed`).
- **Drive watcher** — periodically polls the `/alte-inbox` Drive folder (default
  every 30s, configurable). For each unseen file: download to the filesystem,
  create a `source` row (`type` inferred from MIME), record the Drive file ID for
  idempotency, enqueue an ingest job, and move the Drive file to
  `/alte-processed` (so it is never reprocessed). Runs as part of the server
  process (async task) for the MVP.
- **Gemini provider** — single abstraction with three independently configurable
  operations: `transcribe(audio)`, `embed(texts)`, `chat(messages, context)`.
  Each operation's model is set by env; the operations are decoupled.
- **Postgres + pgvector** — canonical records, chunks, embeddings, retrieval logs.
- **Filesystem** — raw uploaded files and audio blobs under
  `ARTIFACT_STORAGE_DIR`.

The MVP runs API + worker + Drive watcher in one process (async tasks / an
in-process job table). A separate worker process and a real queue are a later
optimization, not required for the loop.

### 3.2 Desktop CLI (Python, `alte`)

Thin HTTP client. Config from `~/.config/alte/config.toml` or env
(`ALTE_SERVER_URL`, `ALTE_TOKEN`). Commands:

```
alte ingest file <path>          # upload .txt/.md/.pdf/.docx
alte record [--title T]          # live mic capture (ffmpeg/arecord/sox) -> POST /ingest/audio
alte ingest audio <path>         # upload a pre-recorded audio file
alte sources                     # list sources + status
alte source rm <id>              # delete a source
alte ask "<question>"            # chat with citations
alte search "<query>"            # raw retrieved chunks (debug)
alte run <retrieval_run_id>      # inspect a past retrieval run
```

The recorder is one isolated module with a common interface and a desktop
backend (`ffmpeg`/`arecord` on Linux, `ffmpeg`/`sox` on macOS). Output downstream
is identical to phone-sourced audio.

### 3.3 Phone Recorder (Go binary, Termux)

Single static binary, one job: **record → upload to Drive inbox**.

- Records via `termux-microphone-record` (requires the Termux:API app).
- Uploads the resulting file to the `/alte-inbox` Drive folder via the Drive API,
  using OAuth credentials stored on first run.
- No transcription or chunking on the phone (the transcript does not exist yet).

Because the watcher is folder-based, any file placed in `/alte-inbox` by any
means (e.g. the Drive Android app) is also ingested — the Go recorder is just the
convenient capture tool.

## 4. Data Model

Postgres tables (extends the sketch in mvp-plan.md):

- **`sources`** — `id`, `type` (`audio|file|text`), `title`, `status`
  (`pending|processing|ready|failed|deleted`), `mime_type`, `original_filename`,
  `artifact_path`, `origin` (`desktop|drive`), `drive_file_id` (nullable, unique),
  `error_message`, `created_at`, `updated_at`.
- **`chunks`** — `id`, `source_id`, `chunk_index`, `content`, `content_hash`,
  `token_count`, `page_number`, `timestamp_start`, `timestamp_end`, `metadata`
  (JSONB), `tsv` (generated tsvector for keyword search), `created_at`.
- **`embeddings`** — `id`, `chunk_id`, `model`, `dimensions`, `embedding`
  (`vector`), `created_at`. (ivfflat/hnsw index for ANN.)
- **`conversations`** — `id`, `title`, `created_at`, `updated_at`.
- **`messages`** — `id`, `conversation_id`, `role`, `content`, `model`,
  `created_at`.
- **`retrieval_runs`** — `id`, `conversation_id`, `message_id`, `query`,
  `rewritten_query`, `model`, `latency_ms`, `created_at`.
- **`retrieval_results`** — `id`, `retrieval_run_id`, `chunk_id`, `rank`, `score`,
  `retrieval_method` (`vector|keyword|metadata|rerank`).
- **`ingest_jobs`** — `id`, `source_id`, `status`, `attempts`, `last_error`,
  `created_at`, `updated_at` (in-process job table for the MVP worker).

`drive_file_id` unique gives idempotency for the watcher: a file is ingested
once even if the poll overlaps.

## 5. API Surface

```
POST   /ingest/file        # multipart; returns {source_id, status}
POST   /ingest/audio       # multipart; returns {source_id, status}
POST   /ingest/text        # json body; returns {source_id, status}
GET    /sources            # list with status + chunk_count
GET    /sources/{id}
DELETE /sources/{id}       # purge rows, vectors, artifact

POST   /search             # {query} -> raw retrieved chunks + scores
POST   /chat               # {question, conversation_id?} -> answer + citations + run_id
GET    /retrieval-runs/{id}
```

`POST /chat` response:

```json
{
  "answer": "string",
  "citations": [
    {"source_id": "s", "title": "t", "chunk_id": "c", "page": 1,
     "timestamp_start": null, "timestamp_end": null}
  ],
  "retrieval_run_id": "string"
}
```

All endpoints require `Authorization: Bearer <ALTE_TOKEN>`.

## 6. Data Flows

**File ingest (desktop):** `alte ingest file` → `POST /ingest/file` → save
artifact + create `source(origin=desktop)` + enqueue → worker extracts text,
chunks, embeds, stores → `ready`.

**Phone audio (Drive inbox):** Go recorder records → uploads to `/alte-inbox` →
watcher detects new file → downloads, creates `source(origin=drive, type=audio,
drive_file_id=...)`, enqueues, moves Drive file to `/alte-processed` → worker
transcribes (Gemini) → chunks → embeds → stores → `ready`.

**Desktop audio:** `alte record` captures locally → `POST /ingest/audio` → same
worker path as phone audio (transcribe → chunk → embed).

**Chat / retrieval:** `alte ask` → `POST /chat` → save user message → optional
query rewrite → vector + keyword + metadata candidates → merge/dedupe →
score-blend rerank → assemble context packet → Gemini → save assistant message +
retrieval run + results → return answer + citations + run_id.

**Deletion:** `alte source rm` → `DELETE /sources/{id}` → delete embeddings,
chunks, retrieval_results referencing them, the source row (or tombstone), and
the filesystem artifact. Deleted content no longer appears in retrieval.

## 7. Retrieval Design

Hybrid candidate generation:

```
top_k vector(query_embedding)  +  top_k keyword(tsv @@ plainto_tsquery)  +  metadata-filtered
```

Merge + dedupe by `chunk_id`, then **score-blend rerank** for the MVP (normalize
each method's scores, weighted sum). Context packet per chunk includes: content,
source title, source URI/id, page or timestamp, relevance score, type.

Grounding prompt:

```
You are answering using retrieved context from the user's memory.
Use only the provided context for factual claims about stored sources.
If the answer is not present in the context, say the memory does not contain enough information.
Always cite the source IDs provided in the context.
```

Context packet format:

```
<context>
  <chunk id="..." source_id="..." title="..." page="...">...</chunk>
</context>
```

## 8. Auth And Networking

- **Desktop ↔ server:** HTTPS + single-user bearer token, reached over
  **Tailscale** (server joins the user's tailnet; no public exposure).
- **Phone ↔ Drive:** the phone authenticates to Google Drive (OAuth on first run
  of the Go recorder). The phone never contacts the server directly.
- **Server ↔ Drive:** the server holds its own Drive credentials (OAuth client or
  service account) scoped to the inbox/processed folders to poll and download.

This is why B was chosen: the phone needs no route to the server.

## 9. Configuration

```
DATABASE_URL=postgresql://...
ALTE_TOKEN=<single-user bearer token>
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3-flash-preview
GEMINI_EMBEDDING_MODEL=<embedding-model-id>
GEMINI_TRANSCRIBE_MODEL=<multimodal-model-id>
ARTIFACT_STORAGE_DIR=./data/artifacts
MAX_UPLOAD_MB=50
CHUNK_TARGET_TOKENS=700
CHUNK_OVERLAP_TOKENS=100

# Drive watcher
GOOGLE_DRIVE_CREDENTIALS=<path or json>
DRIVE_INBOX_FOLDER_ID=...
DRIVE_PROCESSED_FOLDER_ID=...
DRIVE_POLL_INTERVAL_SECONDS=30
```

All model IDs stay configurable; the app must work by changing only the env var
if Google changes a model ID.

## 10. Error Handling

- Ingest failures set `source.status=failed` with `error_message`; surfaced by
  `alte sources`.
- Worker jobs retry with bounded `attempts`; exhausted jobs mark the source
  `failed`.
- Drive watcher is idempotent via `drive_file_id`; a download or parse failure
  leaves the file in `/alte-inbox` (not moved) so it retries next poll, with a
  capped retry count to avoid hot-looping a poison file.
- Chat with no relevant context returns an explicit "not enough information"
  answer rather than hallucinating.
- Upload size enforced by `MAX_UPLOAD_MB`.

## 11. Testing

Server: text chunking, file extraction (txt/md/pdf/docx), source lifecycle,
embedding persistence, vector + keyword search, hybrid merge/rerank, chat
citation formatting, deletion purges all paths, Drive watcher idempotency
(mock Drive), transcription path (mock Gemini).

Desktop CLI: command parsing, config/auth resolution, file upload flow, recorder
backend selection, output rendering for sources/answers/citations.

Phone recorder (Go): record invocation, Drive upload, OAuth token handling
(mocked Drive API).

Manual MVP script: upload a Markdown note; upload a PDF; record audio on the
phone and confirm it appears via the Drive inbox; wait for all `ready`; ask a
question answered by each source; ask one with no answer; confirm citations;
delete one source; confirm it no longer appears.

## 12. Build Phases

1. **Scaffold** — Docker Compose (Postgres+pgvector), FastAPI skeleton, Gemini
   provider, migrations, `alte` CLI skeleton + auth/config, Tailscale
   reachability check.
2. **File ingestion** — `ingest file` end-to-end → chunks + embeddings; `sources`.
3. **Retrieval + search** — hybrid search, `alte search`, retrieval-run logging.
4. **Chat with citations** — `alte ask`, grounded Gemini answers, conversation
   persistence.
5. **Audio (desktop)** — `alte record` + `/ingest/audio` + Gemini transcription.
6. **Audio (phone via Drive)** — Drive watcher + `/alte-inbox` ingestion + Go
   recorder binary.
7. **Deletion** — `source rm` purges relational + vector + artifact.

Files before audio, and desktop audio before phone audio, so each layer is
proven before the next is added.

## 13. Open / Deferred

- Embedding model choice and exact Gemini model IDs (configurable regardless).
- Whether the worker/Drive watcher move to separate processes + a real queue
  post-MVP (in-process for now).
- Durable/derived "memories" and agent tools from the original architecture doc
  remain future work.
