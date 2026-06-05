# Client Architecture: CLI Clients + Central Server

> Status: **iterating**. This doc revises the frontend direction in
> [architecture.md](architecture.md) and [mvp-plan.md](mvp-plan.md). The server
> design in those docs stays largely intact; what changes is that there is **no
> web/GUI frontend** — the clients are command-line.

## Summary Of Decisions

| Decision | Choice |
|----------|--------|
| Topology | Central server, thin clients (one backend, apps are clients over HTTPS) |
| Server | FastAPI + Postgres + `pgvector` + async ingest worker + Gemini — as in the existing docs |
| Server language | **Python** (mature RAG/embedding/extraction ecosystem) |
| Clients | Command-line only — no GUI |
| Desktop client | One **Python** CLI (`alte`), runs on Linux and macOS |
| Mobile client | Pixel 9, runs in **Termux**. Recorder is a small **Go** binary (record + upload) |
| Hosting | Home/desktop box, exposed to the phone via **Tailscale** (private mesh) |
| Auth | Single-user **bearer token** over HTTPS |
| Audio | Full live capture from the CLI (desktop + Termux backends) |
| Transcription | Gemini multimodal (audio in → transcript out), behind a provider abstraction |
| LLM / embeddings | Gemini, each independently configurable via env |

### Why The Languages Split This Way

- **Server = Python.** The heavy work (RAG pipeline, embeddings, PDF/docx
  extraction, chunking, Gemini, pgvector) is Python-first and battle-tested.
- **Desktop CLI = Python.** Thin client (HTTP + shelling to `ffmpeg`/`arecord`).
  No heavy native deps, so it installs cleanly everywhere.
- **Android recorder = Go.** A tiny, self-contained binary whose only job is
  `record → upload`. A single static binary avoids setting up Python in Termux,
  and it is a small, well-bounded unit. The HTTP API is the seam between it and
  the server.

> Note: **chunking cannot happen on the phone for audio.** Chunking is a text
> operation, and the text does not exist until the audio is transcribed. So the
> phone's job is only **record → upload**; transcription + chunking happen on the
> server where Gemini already lives.

## The `alte` CLI (Desktop)

Config from `~/.config/alte/config.toml` or env (`ALTE_SERVER_URL`, `ALTE_TOKEN`).
Commands map directly to the API:

```
alte ingest file <path>          # upload .txt/.md/.pdf/docx
alte record [--title ...]        # live mic capture -> upload audio
alte ingest audio <path>         # upload a pre-recorded audio file
alte sources                     # list sources + status (pending/ready/failed)
alte source rm <id>              # delete a source (purges chunks + embeddings)
alte ask "<question>"            # chat with citations
alte search "<query>"            # raw retrieved chunks (retrieval debug)
alte run <retrieval_run_id>      # inspect a past retrieval run
```

The audio recorder is one isolated module with two backends behind a common
interface:

- **desktop** → `ffmpeg`/`arecord` (Linux), `ffmpeg`/`sox` (macOS)
- **Termux** → `termux-microphone-record` (requires the Termux:API app)

Everything downstream (upload → transcribe → chunk → embed) is identical
regardless of where the audio came from.

## Phone Audio Transport: B (Google Drive Inbox) — LOCKED

The desktop CLIs and the retrieval side (`ask`/`search`/`sources`) are identical
regardless of transport. The only thing the transport decides is **how audio
gets from the phone into the server.** We have locked in **B**.

- **B. Google Drive inbox (chosen):** the phone uploads recordings to a Drive
  folder; the server watches that folder, pulls new files, and ingests them.
  This decouples the phone from the server (no Tailscale needed on the phone
  path) and is offline-friendly. Cost: Google Drive OAuth, a watcher loop, and
  Drive-file→source mapping.
- **A. Direct upload (rejected):** phone POSTs the audio blob straight to the
  server over Tailscale. Simpler, but couples the phone to a reachable server.

The full design lives in [spec.md](spec.md).

## Diagram A — Direct Upload (Go recorder → server)

```mermaid
flowchart TD
    subgraph Devices
        L["Linux CLI<br/>(Python: alte)"]
        M["macOS CLI<br/>(Python: alte)"]
        P["Pixel 9<br/>(Go recorder binary)<br/>termux-microphone-record"]
    end

    L -- "HTTPS + bearer token<br/>(Tailscale)" --> API
    M -- "HTTPS + bearer token<br/>(Tailscale)" --> API
    P -- "POST /ingest/audio<br/>(raw audio blob)" --> API

    subgraph Server["Server (home/desktop box, Docker)"]
        API["FastAPI routes<br/>/ingest /chat /search /sources"]
        W["Ingest worker"]
        G["Gemini client<br/>transcribe / embed / chat"]
        DB[("Postgres + pgvector")]
        FS[["Filesystem<br/>raw files + audio blobs"]]

        API -->|save artifact + enqueue| FS
        API -->|create source row| DB
        API --> W
        W -->|transcribe audio| G
        W -->|extract text + chunk| W
        W -->|embed chunks| G
        W -->|store chunks + vectors| DB
    end

    API -- "answer + citations<br/>+ retrieval_run_id" --> L
```

## Diagram B — Google Drive Inbox (phone never touches the server)

```mermaid
flowchart TD
    subgraph Phone["Pixel 9"]
        REC["Record audio<br/>(any app or Go recorder)"]
    end
    REC -->|upload file| GD["Google Drive<br/>/alte-inbox folder"]

    subgraph Server["Server (home/desktop box, Docker)"]
        POLL["Drive watcher<br/>(poll / push)"]
        API["FastAPI routes"]
        W["Ingest worker"]
        G["Gemini client<br/>transcribe / embed / chat"]
        DB[("Postgres + pgvector")]
        FS[["Filesystem"]]

        POLL -->|new file detected| API
        API -->|pull file from Drive| GD
        API -->|create source + enqueue| W
        API --> FS
        W -->|transcribe| G
        W -->|chunk| W
        W -->|embed| G
        W -->|store| DB
    end

    subgraph Desktop["Linux / macOS"]
        L["Python CLI: alte ask / search"]
    end
    L -- "HTTPS + bearer (Tailscale)" --> API
```

## Build Phases (revised)

1. **Scaffold** — Docker Compose (Postgres+pgvector), FastAPI skeleton, Gemini
   client, migrations, `alte` CLI skeleton + auth/config, Tailscale reachability
   check.
2. **File ingestion** — `ingest file` end-to-end → chunks + embeddings,
   `sources` listing.
3. **Retrieval + search** — hybrid search, `alte search`, retrieval-run logging.
4. **Chat with citations** — `alte ask`, grounded Gemini answers,
   conversation/message persistence.
5. **Audio** — desktop `alte record` + `ingest audio` + Gemini transcription,
   then the Go recorder on the Pixel 9.
6. **Deletion** — `source rm` purges relational + vector + artifact.

Files before audio, as the existing docs recommend.

## Still Open

- Embedding model choice and Gemini model IDs (kept configurable regardless).

Resolved: phone audio transport is **B (Google Drive inbox)**. The Pixel 9 keeps
a small **Go recorder** that records via `termux-microphone-record` and uploads
to the Drive inbox; anything else dropped in that folder is also ingested.
