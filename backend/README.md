# SumitRag Backend

Production-oriented RAG (Retrieval-Augmented Generation) backend built with FastAPI and uv.

## Stack

- Python 3.13+
- FastAPI + Uvicorn
- uv (package & environment management)
- Ruff + Pytest
- PostgreSQL 16 + pgvector (Docker Compose)
- SQLAlchemy 2.0 (async) + Alembic migrations

## Setup

```bash
# Install dependencies (creates .venv + lockfile)
uv sync

# Start PostgreSQL + pgvector (host port 5433)
# Why 5433? Ubuntu system PostgreSQL already owns 5432; we leave it untouched.
docker compose up -d
docker compose ps

# Verify pgvector inside the SumitRag container DB
docker exec sumitrag-db psql -U sumitrag -d sumitrag -c \
  "SELECT extname, extversion FROM pg_extension WHERE extname = 'vector';"

# Run the API (reload = auto-restart on code changes)
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload

# Frontend (Phase 5+): from repo root → frontend/
#   cp .env.example .env.local && npm install && npm run dev
# CORS defaults already allow http://localhost:3000

# Run tests
uv run pytest

# Lint (check)
uv run ruff check app tests

# Format + auto-fix safe lint issues
uv run ruff format app tests
uv run ruff check app tests --fix
```

## Database migrations (Alembic)

Run from `backend/` with Postgres up (`docker compose up -d`).

```bash
# Create a new revision from SQLAlchemy model metadata
uv run alembic revision --autogenerate -m "description"

# Apply all pending migrations
uv run alembic upgrade head

# Inspect state
uv run alembic current
uv run alembic history
```

URL comes from app Settings / `.env` (`sqlalchemy_database_url`) — not from `alembic.ini`.

## Auth cookies (frontend notes)

- Access token: JSON `access_token` (Authorization: Bearer …).
- Refresh token: HttpOnly cookie `refresh_token`, path `/api/v1/auth` — **never** returned in JSON.
- Call refresh/logout with `credentials: 'include'` from an origin listed in `CORS_ORIGINS`.
- Send `Origin: http://localhost:3000` (or your configured frontend) — CSRF protection.
- Local HTTP uses `REFRESH_COOKIE_SECURE=false`; production HTTPS must set `true`.
- Logout clears the refresh cookie and revokes its DB hash. Access JWTs are **not** blacklisted and remain valid until they expire.

## Useful URLs

- Landing: http://127.0.0.1:8000/
- Versioned API: http://127.0.0.1:8000/api/v1/
- Versioned health: http://127.0.0.1:8000/api/v1/health
- Database health: http://127.0.0.1:8000/api/v1/health/db
- Register: `POST` http://127.0.0.1:8000/api/v1/auth/register
- Login: `POST` http://127.0.0.1:8000/api/v1/auth/login (sets HttpOnly `refresh_token` cookie)
- Refresh: `POST` http://127.0.0.1:8000/api/v1/auth/refresh (cookie + `Origin` header)
- Logout: `POST` http://127.0.0.1:8000/api/v1/auth/logout (revokes refresh; access JWT still valid until expiry)
- Current user: `GET` http://127.0.0.1:8000/api/v1/auth/me (Bearer access token)
- Knowledge bases: `http://127.0.0.1:8000/api/v1/knowledge-bases` (Bearer required)
- Documents: `http://127.0.0.1:8000/api/v1/knowledge-bases/{id}/documents` (Bearer required)
- Ops health (unversioned): http://127.0.0.1:8000/health
- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

## Knowledge bases

All endpoints require `Authorization: Bearer <access_token>`.

| Method | Path | Status | Notes |
|--------|------|--------|-------|
| POST | `/api/v1/knowledge-bases` | 201 | Create (`name` required; trimmed) |
| GET | `/api/v1/knowledge-bases?skip=0&limit=20` | 200 | List own KBs only (newest first) |
| GET | `/api/v1/knowledge-bases/{id}` | 200 / 404 | Own KB only |
| PATCH | `/api/v1/knowledge-bases/{id}` | 200 / 404 | Partial update (`name`, `description`) |
| DELETE | `/api/v1/knowledge-bases/{id}` | 204 / 404 | Cascades documents/chunks |

Example create:

```bash
curl -s -X POST http://127.0.0.1:8000/api/v1/knowledge-bases \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"name":"Product Docs","description":"Internal manuals"}'
```

Example list (pagination):

```bash
curl -s "http://127.0.0.1:8000/api/v1/knowledge-bases?skip=0&limit=20" \
  -H "Authorization: Bearer $TOKEN"
```

Errors:
- **401** missing/invalid access token
- **422** invalid body (e.g. blank `name`)
- **404** missing ID **or** another user's KB (same message — no leak)

## Documents (upload & storage)

All endpoints require `Authorization: Bearer <access_token>`. Documents always belong to a Knowledge Base the caller owns.

**Supported formats:** `.pdf`, `.docx`, `.txt`, `.md`  
**Default max size:** `MAX_UPLOAD_BYTES` (10 MiB).  
**Storage:** local filesystem via `STORAGE_BACKEND=local` and `LOCAL_STORAGE_DIR` (default `storage/uploads`). Files use UUID storage keys; original filenames are metadata only. Absolute paths are never returned by the API. Uploaded files are **not** publicly served.

| Method | Path | Status | Notes |
|--------|------|--------|-------|
| POST | `/api/v1/knowledge-bases/{kb_id}/documents` | 201 | Multipart field `file` |
| GET | `/api/v1/knowledge-bases/{kb_id}/documents?skip=0&limit=20` | 200 | Newest first |
| GET | `/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}` | 200 / 404 | Metadata only |
| DELETE | `/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}` | 204 / 404 | Deletes DB row + stored object |

Example upload:

```bash
curl -s -X POST "http://127.0.0.1:8000/api/v1/knowledge-bases/$KB_ID/documents" \
  -H "Authorization: Bearer $TOKEN" \
  -F "file=@./notes.pdf;type=application/pdf"
```

Example list / get / delete:

```bash
curl -s "http://127.0.0.1:8000/api/v1/knowledge-bases/$KB_ID/documents" \
  -H "Authorization: Bearer $TOKEN"

curl -s "http://127.0.0.1:8000/api/v1/knowledge-bases/$KB_ID/documents/$DOC_ID" \
  -H "Authorization: Bearer $TOKEN"

curl -s -X DELETE "http://127.0.0.1:8000/api/v1/knowledge-bases/$KB_ID/documents/$DOC_ID" \
  -H "Authorization: Bearer $TOKEN"
```

Errors:
- **401** missing/invalid access token
- **404** missing KB/document **or** another user's resource
- **413** file exceeds `MAX_UPLOAD_BYTES`
- **415** unsupported extension / MIME / file signature
- **422** empty or invalid upload

**Local storage limitations:** filesystem and database are not one atomic transaction. On DB insert failure after a successful write, the stored object is deleted. Deleting a Knowledge Base cascades DB document rows but does not yet sweep stored files (track for a later cleanup job). Swap `STORAGE_BACKEND` / implement an S3-compatible class behind `app/storage` without changing routes.

## Document text extraction

Internal layer under `app/document_processing/` reads stored objects through the storage abstraction (`storage_key` only — never arbitrary filesystem paths) and returns structured text for future chunking/citations.

| Format | Library | Behavior |
|--------|---------|----------|
| PDF | PyMuPDF | Page-by-page text; page numbers preserved; image/scanned-only PDFs raise an error (no OCR) |
| DOCX | python-docx | Paragraphs + tables in document order |
| TXT | stdlib | UTF-8 / UTF-8 BOM; invalid encoding errors |
| Markdown | stdlib | UTF-8; preserves headings/lists/source Markdown (no HTML render) |

`ExtractionResult` includes combined `text`, ordered `segments` (page/section metadata), `source_filename`, `file_format`, and extractor metadata. Large extracted text is **not** returned by HTTP APIs in this phase.

## Document text chunking

`chunk_extraction(extraction, settings)` in `app/document_processing/chunking.py` splits `ExtractionResult.text` with a deterministic character window:

| Setting | Env | Default |
|---------|-----|---------|
| Chunk size | `CHUNK_SIZE` | 1000 characters |
| Overlap | `CHUNK_OVERLAP` | 150 characters |
| Min useful size | `CHUNK_MIN_SIZE` | 50 characters |

**Boundary preference** (searching backward from the ideal end): paragraph (`\n\n`) → sentence (`.!?…`) → word (whitespace) → hard character cut. Overlap advances without infinite loops; empty/whitespace-only inputs yield no chunks.

**Citation metadata** on each `TextChunk`:
- `chunk_index`, `text`, `start_char` / `end_char` (offsets into normalized `ExtractionResult.text`, end exclusive)
- `page_number` when exactly one page; `page_numbers` for all overlapping pages
- `section_indexes`, `source_filename`, `source_format`, plus chunker metadata

**Limitations:** character-based (not token/tiktoken). Background upload ingestion (Celery) reuses this chunker via `process_document_chunks`.

## Embeddings & pgvector persistence

Service-layer (`app/embeddings/`, `app/services/chunk_persistence.py`, `process_document_chunks`). Triggered asynchronously after upload by the Celery ingestion worker (see below).

| Setting | Default | Notes |
|---------|---------|-------|
| `EMBEDDING_PROVIDER` | `openai` | Swappable via provider protocol |
| `EMBEDDING_MODEL` | `text-embedding-3-small` | |
| `EMBEDDING_DIMENSIONS` | `1536` | Must match `VECTOR(1536)` |
| `EMBEDDING_DISTANCE_METRIC` | `cosine` | Contract for future search |
| `EMBEDDING_BATCH_SIZE` | `100` | Chunks per API request |
| `EMBEDDING_TIMEOUT` | `30` | Seconds |
| `EMBEDDING_MAX_RETRIES` | `3` | Backoff for transient errors |
| `OPENAI_API_KEY` | _(empty)_ | Required for live embedding calls |

**Pipeline:** `ExtractionResult` → `chunk_extraction` → batched OpenAI embeddings → atomic replace of `document_chunks`.

**Idempotency:** generate all embeddings first; only then delete old chunks and insert the new set in one DB transaction. Embedding failures leave existing rows untouched.

**Costs / rate limits:** each chunk is sent to OpenAI; reprocessing increases token usage. Transient 429/timeouts retry; auth/invalid requests do not.

## Background document ingestion (Celery + Redis)

Upload no longer blocks on extraction/embeddings. After a successful store + DB insert, the API enqueues a Celery task with the **document UUID only**.

`Uploaded Document → Celery → extract_stored_document → process_document_chunks → status completed|failed`

| Setting | Default | Notes |
|---------|---------|-------|
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Redis broker |
| `CELERY_RESULT_BACKEND` | `redis://localhost:6379/1` | Result backend |
| `INGESTION_MAX_RETRIES` | `3` | Transient embedding failures |
| `CELERY_TASK_ALWAYS_EAGER` | `false` | `true` runs tasks inline (tests/dev) |

**Docker Compose:** `db` (Postgres/pgvector on host `:5433`) and `redis` (host `:6379`).

```bash
cd backend
docker compose up -d db redis
uv run alembic upgrade head
uv run celery -A app.workers.celery_app.celery_app worker --loglevel=INFO -Q sumitrag
uv run uvicorn app.main:app --reload
```

**Status lifecycle:** `pending` → `processing` → `completed` | `failed`. Atomic claim prevents duplicate processing. Transient embedding errors reset to `pending` for Celery retry; permanent errors set `failed` with a safe `error_message`.

**API:** `GET /api/v1/knowledge-bases/{kb_id}/documents/{doc_id}/status` (JWT + KB ownership). Document list/get responses also include status fields. Redis enqueue failures do **not** fail the upload — the document stays `pending`.

## Vector similarity search

Service-layer retrieval in `app/retrieval/`: query → existing OpenAI embedding provider → pgvector cosine-distance search (`<=>`) scoped to one Knowledge Base → top-K structured hits.

| Setting | Default | Notes |
|---------|---------|-------|
| `RETRIEVAL_DEFAULT_TOP_K` | `5` | |
| `RETRIEVAL_MAX_TOP_K` | `50` | Hard ceiling |
| `RETRIEVAL_SIMILARITY_THRESHOLD` | _(unset)_ | Min **similarity** (`1 - distance`); omit for no filter |
| `RETRIEVAL_MAX_QUERY_LENGTH` | `2000` | Characters |

**Distance vs similarity:** pgvector `<=>` returns **cosine distance** (lower = closer). Results include both `cosine_distance` and `similarity_score = 1 - cosine_distance`. Thresholds are always interpreted as **similarity**, never as raw distance.

**Isolation:** every search joins `document_chunks` → `documents` and filters `knowledge_base_id`. Optional `document_ids` further narrows. Callers that expose HTTP must verify KB ownership before calling `search_knowledge_base`. Storage paths and secrets are stripped from metadata.

**Indexing:** rely on existing `ix_documents_knowledge_base_id` and `ix_document_chunks_document_id` for filtered scans. No HNSW/IVFFlat yet — add a cosine `vector_cosine_ops` ANN index via Alembic when the chunk corpus is large enough that exact search becomes slow.

**Not included yet:** hybrid keyword search, reranking, HNSW/IVFFlat ANN indexes.

## RAG answer generation

Service-layer only (`app/rag/`). Flow:

`question + knowledge_base_id → search_knowledge_base → context builder (tiktoken budget) → OpenAI chat LLM → answer + validated citations`

| Setting | Default | Notes |
|---------|---------|-------|
| `LLM_MODEL` | `gpt-4o-mini` | Chat model (separate from `EMBEDDING_MODEL`) |
| `LLM_TEMPERATURE` | `0.0` | |
| `LLM_TIMEOUT` | `60` | Seconds |
| `LLM_MAX_RETRIES` | `3` | Transient backoff |
| `RAG_MAX_CONTEXT_TOKENS` | `6000` | Packed context budget (`tiktoken` `o200k_base`) |
| `RAG_MAX_QUESTION_LENGTH` | `2000` | Characters |
| `OPENAI_API_KEY` | _(empty)_ | Shared with embeddings; required for live LLM calls |

**No-context:** if retrieval returns zero hits (including after the Phase 4.3.4 similarity threshold), the service returns a fixed message and **does not** call the LLM.

**Context budget:** highest-ranked unique chunks first; stop when the next chunk would exceed `RAG_MAX_CONTEXT_TOKENS`. Source text is not rewritten. Identical `chunk_id`s are de-duplicated.

**Citations:** built only from retrieved chunk metadata (`document_id`, `chunk_id`, page/section fields when present). LLM-supplied chunk IDs are validated against the packed context; unknowns and duplicates are dropped — never fabricated.

**Isolation:** retrieval remains KB-scoped. Callers that expose HTTP must verify Knowledge Base ownership before `generate_answer`.

**Not included yet:** WebSocket streaming, conversation memory/summarization, agents/tools.

## Chat sessions & APIs

Authenticated HTTP under `/api/v1/chat/sessions`. User identity comes only from the JWT (`get_current_user`); request bodies never supply `user_id`.

| Method | Path | Description |
|--------|------|-------------|
| `POST` | `/chat/sessions` | Create session for an owned Knowledge Base |
| `GET` | `/chat/sessions` | List current user's sessions |
| `GET` | `/chat/sessions/{session_id}` | Session + paginated messages (chronological) |
| `DELETE` | `/chat/sessions/{session_id}` | Delete session and messages |
| `POST` | `/chat/sessions/{session_id}/messages` | Persist user message → `generate_answer` → persist assistant + citations |

**Ownership:** session queries filter by authenticated user; creating a session and submitting messages re-check Knowledge Base ownership. Missing and unauthorized resources both return **404**.

**Persistence:** `chat_sessions` + `chat_messages` (Alembic `44a69bb2c5d7`). Assistant citations and model/usage diagnostics are stored in JSONB. If RAG generation fails after the user message is saved, the API returns **502** and the user turn remains.

### Streaming (SSE)

`POST /api/v1/chat/sessions/{session_id}/messages/stream` — same auth/ownership rules as the non-streaming message endpoint.

| Event | Payload (JSON) | When |
|-------|----------------|------|
| `start` | `session_id`, `user_message_id`, `model` | After user message is persisted |
| `token` | `text` | Each answer delta |
| `citation` | citation object | After stream + validated citations |
| `complete` | ids, `answer`, `citations`, `metadata` | After assistant row is persisted |
| `error` | `message` | Failures (generic; no secrets) |

Headers: `Content-Type: text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`.

**Behavior:** user message persisted once; assistant persisted only on successful `complete`. Client disconnect / cancellation / provider errors do **not** save a partial assistant. Empty retrieval streams the no-context message without calling the LLM. Non-streaming `POST .../messages` remains available.

**Not included yet:** WebSockets, conversation memory/summarization, frontend.

### Running tests

```bash
cd backend
uv run pytest
uv run ruff check app tests
uv run ruff format --check app tests
```

LLM calls are mocked in unit/integration tests. Live OpenAI smoke runs only when `OPENAI_API_KEY` is set.

## Project layout

```text
backend/
├── app/
│   ├── main.py          # create_app() factory + uvicorn `app` export
│   ├── api/
│   │   ├── router.py    # Aggregates all feature routers
│   │   └── routes/      # Feature route modules (root, health, ...)
│   ├── core/            # Config, constants, logging, shared core
│   ├── db/              # SQLAlchemy Base, async engine, get_db
│   ├── models/          # User, KnowledgeBase, Document, DocumentChunk
│   ├── schemas/         # Pydantic request/response models
│   ├── services/        # Auth, tokens, KBs, documents, chunk persistence, ingestion
│   ├── document_processing/  # Extractors + character chunking
│   ├── embeddings/      # OpenAI embedding provider + batch service
│   ├── retrieval/       # KB-scoped pgvector cosine search
│   ├── rag/             # Grounded answer generation + citations
│   ├── workers/         # Celery app + ingestion tasks
│   ├── models/          # Includes chat_sessions / chat_messages
│   └── storage/         # Local (S3-ready) object storage backends
├── storage/uploads/     # Local uploads (gitignored; configure via LOCAL_STORAGE_DIR)
├── alembic/
│   ├── env.py           # Async migrations + Base.metadata
│   └── versions/        # Revision scripts
├── alembic.ini
├── docker/
│   └── db/init/         # First-boot SQL (pgvector extension)
├── docker-compose.yml   # PostgreSQL + pgvector (host :5433)
└── tests/
```
