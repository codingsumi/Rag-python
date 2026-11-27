# SumitRag — Project Ledger

> **Single source of truth** for development progress.  
> Workflow for every future task: **READ LEDGER → UNDERSTAND → IMPLEMENT → TEST → UPDATE LEDGER → REPORT**  
> Do not invent completed features. Distinguish **verified** results from **reported** ones.  
> Never store API keys, passwords, tokens, or database credentials in this file.

**Ledger created:** 2026-11-26  
**Last updated:** 2026-11-28 (Phase 5.4 complete)  
**Codebase inspected:** `backend/` + `frontend/` + root `PROJECT_LEDGER.md`

---

## A. Project Overview

| Field | Value |
|---|---|
| **Project name** | SumitRag |
| **Purpose** | Production-oriented RAG (Retrieval-Augmented Generation) backend: ingest documents into knowledge bases, chunk + embed, retrieve via pgvector, serve answers through a versioned FastAPI API |
| **Primary package** | `backend/` (uv + FastAPI); `frontend/` (Next.js App Router) |
| **Current phase** | **Phase 5.4 complete** — Chat UI & SSE integration. Next: later-phase features (memory / OCR / S3). |
| **Git status** | `main` tracking `origin/main` |

### Technology stack (verified)

| Layer | Choice |
|---|---|
| Language | Python **3.13.18** (requires `>=3.13`) |
| Package manager | **uv** 0.13.10 |
| API | FastAPI + Uvicorn |
| Settings | pydantic-settings |
| Lint / format | Ruff |
| Tests | Pytest + pytest-asyncio + httpx |
| Database | PostgreSQL **16** via Docker (`pgvector/pgvector:pg16`) |
| Host DB port | **5433** (system Postgres keeps 5432) |
| Vector extension | **pgvector 0.8.7** (DB extension; verified during Phase 2.4) |
| Python pgvector | `pgvector` **0.5.1** |
| ORM | SQLAlchemy **2.1.9** async (`asyncpg`) |
| Migrations | Alembic **1.20.1** (async env) |
| Embeddings | OpenAI SDK **3.60.0**; `text-embedding-3-small`, **1536** dims, cosine; service-layer batch + pgvector persist |
| Auth | **bcrypt** + **PyJWT** access; opaque refresh cookies (SHA-256 in DB); `/auth/{register,login,refresh,logout,me}` |
| Task queue | **Celery** + **Redis** broker/result; upload enqueues `ingest_document` by document UUID |
| Frontend | **Next.js 16** App Router, TypeScript, Tailwind v4, shadcn/ui, RHF + Zod, Vitest |

### Architecture overview

```text
SumitRag/
├── frontend/                # Next.js UI (Phase 5+)
│   ├── src/app/             # Routes: /, /login, /register, /dashboard, /dashboard/chat
│   ├── src/components/      # Auth, layout, KB, documents, chat, shadcn ui
│   ├── src/lib/api/         # Typed client + auth/KB/docs/chat endpoints
│   ├── src/lib/sse/         # Incremental SSE parser
│   └── src/lib/auth/        # In-memory access token + AuthProvider
└── backend/
    ├── app/
    │   ├── main.py              # create_app() factory + uvicorn entry
    │   ├── api/                 # Versioned routers (/api/v1)
    │   ├── core/                # Settings, constants, logging
    │   ├── db/                  # DeclarativeBase, async engine, get_db
    │   ├── models/              # User → KB → Document/Chunk + ChatSession/Message
    │   ├── schemas/             # health, auth, knowledge_base, document, chat
    │   ├── services/            # auth, tokens, KB, document, chat, ingestion_*
    │   ├── document_processing/ # Extractors + character chunking
    │   ├── embeddings/          # OpenAI provider + batch embed service
    │   ├── retrieval/           # KB-scoped pgvector cosine search
    │   ├── rag/                 # Grounded LLM answers + citations
    │   ├── workers/             # Celery app + ingestion tasks
    │   └── storage/             # Local filesystem backend (S3-ready Protocol)
    ├── storage/uploads/         # Local uploads (gitignored)
    ├── alembic/                 # Async migrations; head = 86e30aa2fbfa
    ├── docker/db/init/          # First-boot CREATE EXTENSION vector
    ├── docker-compose.yml       # sumitrag-db :5433 + sumitrag-redis :6379
    ├── tests/
    └── README.md
```

- Public API under `/api/v1`; unversioned `/` and `/health` for landing / ops probes.
- DB URL from `Settings.sqlalchemy_database_url` (env / `.env`), never hardcoded in Alembic ini.
- Engine attached on lifespan startup; disposed on shutdown.
- Celery worker shares Settings + DB; processes documents asynchronously after upload.

---

## B. Development Roadmap

### Phase 1 — FastAPI Foundation

- [x] **1.1** Project bootstrap with uv + `pyproject.toml` — completed 2026-11-26
- [x] **1.2** Modular app package layout (`api`, `core`, `schemas`, `services`) — completed 2026-11-26
- [x] **1.3** Application factory (`create_app`) + Uvicorn entry — completed 2026-11-26
- [x] **1.4** API versioning (`/api/v1`) + root/health routes — completed 2026-11-26
- [x] **1.5** Settings via pydantic-settings + `.env.example` — completed 2026-11-26
- [x] **1.6** Ruff configuration + Pytest baseline — completed 2026-11-26
- [x] **1.7** Logging + request access middleware — completed 2026-11-26
- [x] **1.8** CORS middleware — completed 2026-11-26

### Phase 2 — Database Foundation

- [x] **2.1** Docker PostgreSQL + pgvector configuration (host port 5433) — completed 2026-11-26
- [x] **2.2** SQLAlchemy 2.0 async setup (`Base`, engine, session, lifespan) — completed 2026-11-26
- [x] **2.3** Alembic async migrations wired to Settings — completed 2026-11-26
- [x] **2.4** Initial database models + pgvector migration (`e5f04a8313a2`) — completed 2026-11-26
- [x] **2.5** Database health-check endpoint `GET /api/v1/health/db` — completed 2026-11-26

### Phase 3 — Authentication System

- [x] **3.1** Password hashing + JWT security utils (`app/core/security.py`) — completed 2026-11-26
- [x] **3.2** Auth Pydantic schemas + auth service (no API routes yet) — completed 2026-11-26
- [x] **3.3** Auth API routes (`/register`, `/login`, `/me`) + `get_current_user` — completed 2026-11-26
- [x] **3.4** Refresh tokens, rotation, reuse detection, logout (HttpOnly cookie) — completed 2026-11-26
- [ ] **3.5** Final auth phase review / docs polish (optional)

### Phase 4 — Knowledge Bases & Documents

- [x] **4.1** Knowledge Base CRUD APIs (owner-scoped) — completed 2026-11-26
- [x] **4.2** Document upload & local storage (no parsing/embeddings) — completed 2026-11-26
- [x] **4.3.1** Document text extraction (PDF/DOCX/TXT/MD) — completed 2026-11-26
- [x] **4.3.2** Character-based text chunking — completed 2026-11-26
- [x] **4.3.3** Embeddings + pgvector persistence — completed 2026-11-26
- [x] **4.3.4** Vector similarity search & retrieval — completed 2026-11-27
- [x] **4.4.1** RAG answer generation service — completed 2026-11-27
- [x] **4.4.2** Chat sessions & HTTP APIs — completed 2026-11-28
- [x] **4.4.3** Streaming responses (SSE) — completed 2026-11-28
- [x] **4.5.1** Background document ingestion (Celery + Redis) — completed 2026-11-28

### Phase 5 — Frontend

- [x] **5.1** Frontend foundation & authentication — completed 2026-11-28
- [x] **5.2** Knowledge Base management UI — completed 2026-11-28
- [x] **5.3** Document upload & ingestion UI — completed 2026-11-28
- [x] **5.4** Chat UI & SSE integration — completed 2026-11-28

### Later

- [ ] Conversation memory / OCR / S3 — not started

---

## C. Completed Work

### 1.x — FastAPI Foundation (2026-11-26)

1. **What was implemented**  
   uv-managed backend package; FastAPI app factory; versioned API; welcome + liveness endpoints; pydantic-settings; Ruff; Pytest; structured logging and `RequestLoggingMiddleware`; CORS.

2. **Important files**  
   `backend/app/main.py`, `backend/app/api/router.py`, `backend/app/api/routes/{root,health}.py`, `backend/app/core/{config,constants,logging}.py`, `backend/app/schemas/health.py`, `backend/pyproject.toml`, `backend/tests/test_{app_factory,health,logging}.py`, `backend/README.md`

3. **Dependencies**  
   `fastapi`, `uvicorn[standard]`, `pydantic-settings`; dev: `httpx`, `pytest`, `ruff`

4. **Technical decisions**  
   App factory for testable instances; `/api/v1` prefix for future breaking changes; unversioned `/health` for ops probes.

5. **Database / migrations** — none

6. **Tests / validation (historical, reported in prior session)**  
   Early phases reported progressive counts (e.g. ~11–12 after logging/config). **Not re-isolated here.**

7. **Limitations**  
   No auth; no domain APIs beyond health/root.

---

### 2.1 — Docker PostgreSQL + pgvector (2026-11-26)

1. **What was implemented**  
   Compose service `sumitrag-db` (`pgvector/pgvector:pg16`); init SQL enabling `vector`; Settings fields for Postgres + `sqlalchemy_database_url`; host port **5433**.

2. **Important files**  
   `backend/docker-compose.yml`, `backend/docker/db/init/01-extensions.sql`, `backend/app/core/config.py`, `backend/.env.example`, `backend/tests/test_config_database_url.py`

3. **Dependencies** — none new (infra)

4. **Technical decisions**  
   System Postgres on 5432 left untouched; SumitRag uses Docker on **5433** because system cluster lacked usable pgvector extension files and installing system packages was avoided.

5. **Database**  
   Extension also created on first volume bootstrap via init script; later also ensured in Alembic upgrade (2.4).

6. **Tests**  
   Config URL/port tests added. Historical report: 12 passed after port shift.

7. **Limitations**  
   Agent Docker socket often `permission denied` without user docker-group; local `docker compose up -d` required. Init script runs only on first volume create.

---

### 2.2 — SQLAlchemy 2.0 async foundation (2026-11-26)

1. **What was implemented**  
   `DeclarativeBase`; `create_async_engine` + pool settings; `async_sessionmaker`; `get_db` FastAPI dependency; lifespan attach/dispose.

2. **Important files**  
   `backend/app/db/{__init__,base,session}.py`, `backend/app/main.py` (lifespan), `backend/tests/test_db_session.py`, `backend/tests/conftest.py`

3. **Dependencies**  
   `sqlalchemy[asyncio]`, `asyncpg`, `pytest-asyncio`

4. **Technical decisions**  
   Pool: `pool_pre_ping`, size 5, overflow 10, timeout 30, recycle 1800; `expire_on_commit=False`; no models in this step.

5. **Database / migrations** — none

6. **Tests**  
   Historical report: **17 passed**, Ruff clean.

7. **Limitations**  
   No live connectivity endpoint yet (added in 2.5).

---

### 2.3 — Alembic async migrations (2026-11-26)

1. **What was implemented**  
   Alembic project; async `env.py` reading URL from Settings; `target_metadata = Base.metadata`; `import app.models` for autogenerate; README migration docs.

2. **Important files**  
   `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/versions/`, `backend/app/models/__init__.py` (hook), `backend/tests/test_alembic_config.py`

3. **Dependencies**  
   `alembic>=1.20.1`

4. **Technical decisions**  
   No `sqlalchemy.url` in `alembic.ini` (credentials stay in env/Settings). Empty wiring-check revision created then removed — first real revision deferred to 2.4.

5. **Database**  
   Connected successfully; history empty until 2.4.

6. **Tests**  
   Historical report: **21 passed**, Ruff clean; `alembic current` connected.

7. **Limitations**  
   No schema revisions until 2.4.

---

### 2.4 — Core models + pgvector migration (2026-11-26)

1. **What was implemented**  
   Models: `User`, `KnowledgeBase`, `Document`, `DocumentChunk`; `DocumentStatus` enum; `TimestampMixin`; embedding constants; Alembic revision creating extension + tables; Settings embedding fields (no OpenAI calls).

2. **Important files**  
   `backend/app/models/{user,knowledge_base,document,document_chunk,enums,mixins,__init__}.py`, `backend/app/core/constants.py`, `backend/app/core/config.py`, `backend/alembic/versions/e5f04a8313a2_add_core_models_and_pgvector.py`, `backend/alembic/env.py`, `backend/tests/test_models.py`

3. **Dependencies**  
   `pgvector` (Python package; locked **0.5.1**)

4. **Technical decisions**  
   - Embedding dims centralized (`EMBEDDING_DIMENSIONS = 1536`).  
   - `chunk_metadata` Python attr → DB column `metadata` (SQLAlchemy reserved name).  
   - Autogenerate reviewed/fixed: added `CREATE EXTENSION IF NOT EXISTS vector`; downgrade **does not** drop extension.  
   - File bytes not stored — `storage_path` only.

5. **Database / migration**  
   - Revision ID: **`e5f04a8313a2`** (`add_core_models_and_pgvector`)  
   - Applied: `uv run alembic upgrade head`  
   - Verified (Phase 2.4 session): extension `vector` **0.8.7**, tables present, `embedding` type `vector(1536)`, unique `uq_document_chunks_document_id_chunk_index`

6. **Tests**  
   Historical report after 2.4: **31 passed**, Ruff clean.

7. **Limitations**  
   No HNSW/IVFFlat index yet; no auth hashing implementation; no CRUD APIs; OpenAI key unused.

---

### 2.5 — Database health-check endpoint (2026-11-26)

1. **What was implemented**  
   `GET /api/v1/health/db` using `Depends(get_db)` + `SELECT 1`; `DatabaseHealthResponse`; 200 healthy / 503 unhealthy without leaking internals; README URL.

2. **Important files**  
   `backend/app/api/routes/health.py`, `backend/app/schemas/health.py`, `backend/tests/test_db_health.py`, `backend/README.md`

3. **Dependencies** — none new

4. **Technical decisions**  
   Failures logged via `app_logger.exception`; response never includes credentials, URLs, or exception text. Existing liveness routes unchanged.

5. **Database / migrations** — none

6. **Tests / validation**  
   - Prior session (reported): **34 passed**, live Docker check HTTP 200.  
   - **Ledger init re-verification (2026-11-26):** `uv run pytest` → **34 passed**, 1 Starlette/httpx deprecation warning; `uv run ruff check app tests` → **All checks passed**; `uv run alembic current` → **`e5f04a8313a2 (head)`**; live success path of `test_db_health_success_against_running_postgres` **passed** (Postgres reachable on 5433).

7. **Limitations**  
   Readiness checks DB connectivity only (not migrations depth, disk, or embedding provider). Docker CLI from agent may still hit socket permission issues; DB itself was reachable for tests/alembic.

---

### 3.1 — Password hashing + JWT security utils (2026-11-26)

1. **What was implemented**  
   bcrypt password hashing; PyJWT access-token create/decode; Settings for `SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES`; `.env` / `.env.example` auth vars. **No auth HTTP endpoints yet.**

2. **Important files**  
   `backend/app/core/security.py`, `backend/app/core/config.py`, `backend/.env.example`, `backend/tests/test_security.py`

3. **Dependencies**  
   `bcrypt` **5.0.0**, `PyJWT` **2.15.1**

4. **Technical decisions**  
   - bcrypt (not passlib) for Python 3.13 friendliness.  
   - JWT `sub` = user UUID string; claim `type=access`; no passwords in tokens.  
   - Secrets only via env/Settings — never hardcoded production keys in code.

5. **Database / migrations** — none

6. **Tests**  
   Reported after 3.1: **41 passed** (includes `test_security.py`), Ruff clean.

7. **Limitations**  
   No register/login routes; no `get_current_user`; refresh tokens deferred.

---

### 3.2 — Auth schemas + auth service (2026-11-26)

1. **What was implemented**  
   Pydantic auth schemas; `register_user` / `authenticate_user` service; email normalization; safe auth error types. **Still no auth HTTP endpoints.**

2. **Important files**  
   - Created: `backend/app/schemas/auth.py`, `backend/app/services/auth.py`, `backend/tests/test_auth_service.py`  
   - Updated: `backend/app/services/__init__.py`, `PROJECT_LEDGER.md`, `backend/pyproject.toml` / `uv.lock` (`email-validator`)

3. **Functions / types**  
   - Schemas: `UserRegister`, `UserLogin`, `TokenResponse`, `UserResponse`  
   - Service: `normalize_email`, `get_user_by_email`, `register_user`, `authenticate_user`  
   - Errors: `AuthError`, `EmailAlreadyRegisteredError`, `InvalidCredentialsError`, `InactiveUserError`

4. **Dependencies**  
   `email-validator` **2.4.0** (for Pydantic `EmailStr`)

5. **Technical / security decisions**  
   - Business logic in `services/` only — routes deferred to 3.3.  
   - Duplicate email → `EmailAlreadyRegisteredError`.  
   - Login: unknown email **and** wrong password share **"Invalid email or password"** (no email enumeration).  
   - Inactive users → `InactiveUserError` after successful password verify.  
   - Passwords hashed via existing `hash_password`; never returned in `UserResponse`.  
   - Tokens via existing `create_access_token`; `sub` = user UUID.

6. **Database / migrations** — none (reused existing `User` model)

7. **Tests / validation (verified this task)**  
   - `uv run pytest` → **54 passed**, 1 Starlette/httpx deprecation warning  
   - `uv run ruff check app tests` → **All checks passed**  
   - Coverage: schema validation, successful register, duplicate email, hash storage, login success/failure, nonexistent user, inactive user, token `sub`

8. **Limitations**  
   No `/api/v1/auth/*` routes yet; no Bearer dependency; no refresh/password-reset.

---

### 3.3 — Authentication API routes (2026-11-26)

1. **What was implemented**  
   Auth router + Bearer `get_current_user` dependency; register/login/me endpoints; route tests; README auth URLs. Scope includes what was previously listed as 3.4 (`/me` + dependency).

2. **Important files**  
   - Created: `backend/app/api/routes/auth.py`, `backend/app/api/dependencies/{__init__,auth}.py`, `backend/tests/test_auth_routes.py`  
   - Updated: `backend/app/api/router.py`, `backend/README.md`, `PROJECT_LEDGER.md`

3. **Endpoints**  

   | Method | Path | Success | Error codes |
   |---|---|---|---|
   | POST | `/api/v1/auth/register` | **201** `UserResponse` | **409** duplicate; **422** validation |
   | POST | `/api/v1/auth/login` | **200** `TokenResponse` | **401** bad credentials; **403** inactive |
   | GET | `/api/v1/auth/me` | **200** `UserResponse` | **401** missing/invalid/expired/deleted user; **403** inactive |

4. **Dependencies / reuse**  
   - `Depends(get_db)`, `register_user`, `authenticate_user`, `decode_access_token`, `HTTPBearer`  
   - No new Python packages; no Alembic migrations

5. **Security decisions**  
   - Identity only from verified JWT `sub` (never body/path).  
   - `UserResponse` never includes password/hash.  
   - Auth errors map to safe HTTP details; no token/password logging.  
   - Inactive: login + `/me` → **403**; unknown/wrong password → same **401** message.

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **69 passed**, 1 Starlette/httpx warning  
   - `uv run ruff check app tests` → **All checks passed**  
   - Live smoke: register **201**, login **200**, me **200**, `/docs` **200** against Docker Postgres

7. **Limitations**  
   No refresh tokens, logout/revocation, password reset, or email verification.

---

### 3.4 — Refresh tokens, rotation & logout (2026-11-26)

1. **What was implemented**  
   Opaque refresh tokens (≥256-bit); DB stores SHA-256 only; HttpOnly cookie delivery; rotation with `SELECT FOR UPDATE`; family revoke on reuse; login sets cookie; `/refresh` + `/logout`; CSRF Origin check; Settings + README; Alembic migration.

2. **Important files**  
   - Created: `app/models/refresh_token.py`, `app/services/token.py`, `app/core/cookies.py`, `app/api/dependencies/csrf.py`, `tests/test_refresh_tokens.py`, `alembic/versions/3e1e1bf857dd_add_refresh_tokens.py`  
   - Updated: `app/models/user.py`, `app/models/__init__.py`, `app/api/routes/auth.py`, `app/core/config.py`, `.env.example`, `README.md`, `PROJECT_LEDGER.md`

3. **Endpoints**

   | Method | Path | Notes |
   |---|---|---|
   | POST | `/api/v1/auth/login` | Access JWT in JSON + HttpOnly refresh cookie |
   | POST | `/api/v1/auth/refresh` | Rotate refresh; new access JWT; requires trusted `Origin` |
   | POST | `/api/v1/auth/logout` | Revoke refresh hash; clear cookie; **204**; idempotent |

4. **Migration**  
   - Revision: **`3e1e1bf857dd`** (`add_refresh_tokens`)  
   - Head verified; downgrade/upgrade smoke passed

5. **Security decisions**  
   - Refresh = opaque `secrets.token_urlsafe(32)`; never JWT; never in JSON/logs/DB plaintext.  
   - Cookie: HttpOnly, path `/api/v1/auth`, SameSite configurable (default lax), Secure flag env-driven.  
   - CSRF: `Origin` must be in `CORS_ORIGINS` for refresh/logout.  
   - Reuse of rotated token → revoke entire `family_id`.  
   - Logout does **not** blacklist access JWTs (valid until `exp`) — documented.

6. **Tests / validation (verified)**  
   - `uv run pytest` → **84 passed**  
   - Ruff → **All checks passed**  
   - Live: login 200 (cookie HttpOnly) → refresh 200 → logout 204; refresh not in JSON

7. **Limitations**  
   No access-token blacklist; no email verification / password reset / OAuth.

---

### 4.1 — Knowledge Base CRUD APIs (2026-11-26)

1. **What was implemented**  
   Owner-scoped KB create/list/get/patch/delete; Pydantic schemas; service layer; routes under `/api/v1/knowledge-bases`; pagination; README + tests. Reused existing `KnowledgeBase` model (CASCADE docs/chunks on delete).

2. **Important files**  
   - Created: `app/schemas/knowledge_base.py`, `app/services/knowledge_base.py`, `app/api/routes/knowledge_bases.py`, `tests/test_knowledge_bases.py`  
   - Updated: `app/api/router.py`, `backend/README.md`, `PROJECT_LEDGER.md`

3. **Endpoints**

   | Method | Path | Auth | Status |
   |---|---|---|---|
   | POST | `/api/v1/knowledge-bases` | Bearer | **201** |
   | GET | `/api/v1/knowledge-bases` | Bearer | **200** (`skip`/`limit`) |
   | GET | `/api/v1/knowledge-bases/{id}` | Bearer | **200** / **404** |
   | PATCH | `/api/v1/knowledge-bases/{id}` | Bearer | **200** / **404** |
   | DELETE | `/api/v1/knowledge-bases/{id}` | Bearer | **204** / **404** |

4. **Database / migrations**  
   - **None** — existing model sufficient. Alembic head remains **`3e1e1bf857dd`**.  
   - Delete uses ORM delete; FK `ondelete=CASCADE` + `cascade="all, delete-orphan"` removes related documents/chunks.

5. **Ownership enforcement**  
   - `user_id` always from `get_current_user`, never from request body.  
   - Queries filter `KnowledgeBase.user_id == current_user.id`.  
   - Missing vs other-owner → same **404** `"Knowledge base not found"`.

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **101 passed**  
   - Ruff → **All checks passed**  
   - Live two-user smoke: A creates KB; A lists total=1; B GET → **404**; `/docs` **200**

7. **Limitations**  
   No document upload/ingestion yet (Phase 4.2). No sharing/collaboration across users.

---

### 4.2 — Document Upload & Local Storage (2026-11-26)

1. **What was implemented**  
   Owner-scoped multipart document upload/list/get/delete under a Knowledge Base; storage abstraction (`StorageBackend` Protocol + `LocalStorage`); centralized upload validation (extension, MIME, signatures); Settings for storage backend / dir / max size; README + `.env.example` + gitignore for uploads. **No** parsing, chunking, embeddings, or S3.

2. **Important files**  
   - Created: `app/storage/{__init__,base,local,exceptions}.py`, `app/services/{document,upload_validation}.py`, `app/schemas/document.py`, `app/api/routes/documents.py`, `tests/test_document_upload.py`  
   - Updated: `app/core/config.py`, `app/api/router.py`, `backend/.env.example`, `backend/.env` (local), `backend/.gitignore`, `backend/README.md`, `backend/pyproject.toml` / `uv.lock` (`python-multipart`), `PROJECT_LEDGER.md`

3. **Endpoints**

   | Method | Path | Auth | Status |
   |---|---|---|---|
   | POST | `/api/v1/knowledge-bases/{kb_id}/documents` | Bearer | **201** (multipart `file`) |
   | GET | `/api/v1/knowledge-bases/{kb_id}/documents` | Bearer | **200** (`skip`/`limit`, newest first) |
   | GET | `/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}` | Bearer | **200** / **404** |
   | DELETE | `/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}` | Bearer | **204** / **404** |

4. **Storage architecture**  
   - `Document.storage_path` stores a **relative UUID key** (`{kb_id}/{uuid}{ext}`), never an absolute path.  
   - Original filename kept only as `Document.filename` metadata.  
   - MIME stored in `Document.file_type`; status defaults to `pending`.  
   - Streamed writes (64 KiB chunks); path-traversal rejected; empty/oversized cleaned up.  
   - DB insert failure after store → delete stored object. Delete commits DB first, then best-effort file remove (missing files OK).

5. **Upload validation**  
   - Extensions: `.pdf`, `.docx`, `.txt`, `.md`  
   - MIME allowlists + magic-byte checks (PDF `%PDF`, DOCX ZIP `PK\x03\x04`, text UTF-8 / no NUL)  
   - Empty → **422**; unsupported / signature / MIME mismatch → **415**; oversize → **413**  
   - Default `MAX_UPLOAD_BYTES=10485760` (10 MiB)

6. **Database / migrations**  
   - **None** — existing `documents` columns sufficient. Alembic head remains **`3e1e1bf857dd`**.

7. **Ownership / security**  
   - `get_current_user` + owned KB check before any file op.  
   - Document must belong to requested KB.  
   - Other user's KB/doc → **404**.  
   - API never returns `storage_path` / absolute paths; files not publicly served.

8. **Tests / validation (verified this task)**  
   - `uv run pytest` → **127 passed**, 1 warning (Starlette TestClient/httpx)  
   - Ruff format check + `ruff check` → **All checks passed**  
   - `alembic current` → **`3e1e1bf857dd (head)`**  
   - Live smoke: PDF/MD/TXT/DOCX upload **201**; list total=4; owner get **200**; other user get/upload/delete **404**; owner delete **204** + file removed; PNG **415**; empty **422**

9. **Limitations**  
   - FS + DB not atomic (documented cleanup paths).  
   - KB cascade delete does not yet sweep orphaned storage files.  
   - No parsing/chunking/embeddings/RAG (Phase 4.3).  
   - Local disk only; S3 via new `StorageBackend` impl later.

---

### 4.3.1 — Document Text Extraction (2026-11-26)

1. **What was implemented**  
   Dedicated `app/document_processing/` layer with format extractors (PDF/DOCX/TXT/MD), registry, and `extract_stored_document` service. Reads via storage `read_bytes` (storage key only). Structured `ExtractionResult` + segments for future chunking/citations. **No** HTTP extraction endpoint, chunking, embeddings, OCR, or OpenAI calls.

2. **Important files**  
   - Created: `app/document_processing/{__init__,models,exceptions,registry,service}.py`, `app/document_processing/extractors/{__init__,base,pdf,docx,txt,markdown}.py`, `tests/test_document_extraction.py`  
   - Updated: `app/storage/{base,local}.py` (`read_bytes`), `backend/pyproject.toml` / `uv.lock`, `backend/README.md`, `PROJECT_LEDGER.md`

3. **Extractors**

   | Format | Implementation | Notes |
   |---|---|---|
   | PDF | PyMuPDF **2.2** | Page-by-page; page numbers; image-only → `ImageOnlyDocumentError` (no OCR) |
   | DOCX | python-docx **1.2.0** | Paragraphs + tables in body order |
   | TXT | UTF-8 / utf-8-sig | BOM stripped; invalid encoding → `InvalidEncodingError` |
   | MD | UTF-8 / utf-8-sig | Preserves Markdown source; block segments |

4. **Result shape**  
   `ExtractionResult`: `text`, `segments` (`page_number` / `section_index` / `kind`), `source_filename`, `file_format`, `metadata` (extractor, counts, flags). Not exposed as large API response bodies.

5. **Database / migrations** — none (extraction is in-memory / service-only).

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **140 passed**, 1 warning  
   - Ruff format + lint → **All checks passed**  
   - Live upload smoke still OK (upload/list/get/delete) + service extract against stored TXT → `extract_ok`

7. **Limitations**  
   - No OCR for scanned PDFs.  
   - No chunking / embeddings / retrieval yet (**4.3.2+**).  
   - Extraction not wired into upload pipeline or background workers yet.  
   - Complex DOCX (headers/footers/text boxes) not fully covered.

---

### 4.3.2 — Document Text Chunking (2026-11-26)

1. **What was implemented**  
   Character-based chunker consuming `ExtractionResult`; `chunk_extraction()` service; Settings for size/overlap/min; `TextChunk` citation metadata (offsets into normalized source text; multi-page refs). **No** embeddings, DB persistence, HTTP endpoints, or workers.

2. **Important files**  
   - Created: `app/document_processing/chunkers/{__init__,base,character}.py`, `app/document_processing/chunking.py`, `tests/test_document_chunking.py`  
   - Updated: `app/document_processing/{models,exceptions,__init__}.py`, `app/core/config.py`, `backend/.env.example`, `backend/.env`, `backend/README.md`, `PROJECT_LEDGER.md`

3. **Algorithm & defaults**  
   - Window size **1000**, overlap **150**, min useful **50** (`CHUNK_SIZE` / `CHUNK_OVERLAP` / `CHUNK_MIN_SIZE`).  
   - Boundary preference: paragraph → sentence → word → hard cut.  
   - Overlap advance guarded against non-progress / infinite loops.  
   - Empty / whitespace-only → no chunks; invalid config → `ChunkConfigError`.

4. **Metadata**  
   - `start_char`/`end_char` into `ExtractionResult.text` (end exclusive).  
   - `page_numbers` for all overlapping pages; `page_number` only when exactly one.  
   - `section_indexes`, `source_filename`, `source_format`, segment kinds.

5. **Database / migrations** — none.

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **157 passed**, 1 warning  
   - Ruff format + lint → **All checks passed**

7. **Limitations**  
   - Character-based (not token-aware).  
   - Not wired into ingestion/upload pipeline.  
   - No embedding generation or `document_chunks` persistence yet (**4.3.3**).

---

### 4.3.3 — Embedding Generation & pgvector Persistence (2026-11-26)

1. **What was implemented**  
   OpenAI async embedding provider with batching/retries; `embed_text_chunks`; atomic `replace_document_chunks` into existing `document_chunks` (`VECTOR(1536)`); `process_document_chunks` pipeline (chunk → embed → persist). **No** HTTP endpoints, workers, or auto-upload processing. **No** migration (schema already sufficient).

2. **Important files**  
   - Created: `app/embeddings/{__init__,base,openai,service,models,exceptions}.py`, `app/services/chunk_persistence.py`, `app/services/document_ingestion.py`, `tests/test_embeddings.py`, `tests/test_chunk_persistence.py`  
   - Updated: `app/core/config.py`, `backend/pyproject.toml` / `uv.lock` (`openai`), `backend/.env.example`, `backend/.env`, `backend/README.md`, `tests/test_refresh_tokens.py` (httpx2 cookie-jar helper), `PROJECT_LEDGER.md`

3. **Configuration**  
   - Model `text-embedding-3-small`, dims **1536**, cosine  
   - `EMBEDDING_BATCH_SIZE=100`, `EMBEDDING_TIMEOUT=30`, `EMBEDDING_MAX_RETRIES=3`  
   - `OPENAI_API_KEY` from env (never hardcoded)

4. **Idempotency**  
   - Embeddings generated **before** DB mutation.  
   - Then delete existing rows for `document_id` + insert new set in one transaction.  
   - Embedding failure leaves prior chunks intact.

5. **Database / migrations** — none; Alembic head remains **`3e1e1bf857dd`**.

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **174 passed**  
   - Ruff format + lint → **All checks passed**  
   - `alembic current` → **`3e1e1bf857dd (head)`**  
   - Live OpenAI smoke → **skipped** (`OPENAI_API_KEY` empty in Settings)

7. **Limitations**  
   - Not auto-triggered on upload; no workers/HTTP.  
   - No similarity search / RAG chat (**4.3.4**).  
   - No ANN index yet.  
   - Live provider call not validated in this environment.

---

### 4.3.4 — Vector Similarity Search & Retrieval (2026-11-27)

1. **What was implemented**  
   `search_knowledge_base` in `app/retrieval/`: validate query → reuse embedding provider for one query vector → pgvector `<=>` cosine-distance search filtered by KB (optional document IDs) → top-K `RetrievalHit`s with distance + similarity + citation metadata. **No** HTTP/chat/LLM. **No** ANN migration.

2. **Important files**  
   - Created: `app/retrieval/{__init__,models,service,exceptions}.py`, `tests/test_vector_search.py`  
   - Updated: `app/core/config.py`, `backend/.env.example`, `backend/.env`, `backend/README.md`, `PROJECT_LEDGER.md`

3. **Similarity semantics**  
   - Distance: raw `<=>` (lower better).  
   - `similarity_score = 1 - cosine_distance`.  
   - Threshold filters on **similarity** (`distance <= 1 - threshold`).  
   - Distance expression `cast(... <=> ..., Float)` so pgvector result typing does not break row decoding.

4. **Defaults**  
   - `top_k=5`, max `50`; threshold unset (no filter); max query length `2000`.

5. **Indexes / migrations**  
   - Reuse `ix_documents_knowledge_base_id`, `ix_document_chunks_document_id`.  
   - **No** HNSW/IVFFlat yet — document when to add cosine ANN.  
   - Alembic head remains **`3e1e1bf857dd`**.

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **183 passed**  
   - Ruff format + lint → **All checks passed**  
   - Live OpenAI smoke → **skipped** (no API key)

7. **Limitations**  
   - Exact search only (no ANN).  
   - No RAG answer generation / chat HTTP.  
   - Ownership verification is caller's responsibility.

---

### 4.4.1 — RAG Answer Generation Service (2026-11-27)

1. **What was implemented**  
   `generate_answer` in `app/rag/`: validate question → reuse `search_knowledge_base` → tiktoken context builder → OpenAI chat structured parse (`LLMGroundedAnswer`) → validate/drop unknown citation IDs → `RagAnswerResult`. No-context short-circuit (no LLM). **No** chat HTTP, streaming, history, agents, or migration.

2. **Important files**  
   - Created: `app/rag/{__init__,models,exceptions,prompts,context_builder,llm,service}.py`, `tests/test_rag_generation.py`  
   - Updated: `app/core/{config,constants}.py`, `backend/pyproject.toml` / `uv.lock` (`tiktoken`), `backend/.env.example`, `backend/.env` (appended LLM keys only), `backend/README.md`, `PROJECT_LEDGER.md`

3. **Configuration**  
   - `LLM_MODEL=gpt-4o-mini`, `LLM_TEMPERATURE=0.0`, `LLM_TIMEOUT=60`, `LLM_MAX_RETRIES=3`  
   - `RAG_MAX_CONTEXT_TOKENS=6000` (tiktoken `o200k_base`), `RAG_MAX_QUESTION_LENGTH=2000`  
   - Reuses `OPENAI_API_KEY` (never logged)

4. **Grounding / citations**  
   - System prompt `v1`: answer from context only; treat docs as untrusted; refuse invented citations.  
   - Citations from retrieved metadata only; unknown LLM chunk IDs rejected.  
   - Threshold filtering remains solely in retrieval (4.3.4).

5. **Database / migrations** — none; Alembic head remains **`3e1e1bf857dd`**.

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **209 passed**, **1 skipped** (live OpenAI smoke; no API key)  
   - Ruff check + format → **All checks passed**  
   - `alembic current` → **`3e1e1bf857dd (head)`**  
   - Live OpenAI smoke → **skipped** (`OPENAI_API_KEY` empty)

7. **Limitations**  
   - No chat/session models or HTTP endpoints (**4.4.2**).  
   - No streaming / conversation memory.  
   - Ownership verification remains the caller's responsibility.

---

### 4.4.2 — Chat Sessions & APIs (2026-11-28)

1. **What was implemented**  
   `ChatSession` / `ChatMessage` models; Alembic `44a69bb2c5d7`; authenticated CRUD under `/api/v1/chat/sessions`; message submit calls existing `generate_answer`, persists citations + model/usage metadata. **No** streaming, memory, agents, or workers.

2. **Important files**  
   - Created: `app/models/{chat_session,chat_message}.py`, `app/schemas/chat.py`, `app/services/chat.py`, `app/api/routes/chat.py`, `app/api/dependencies/providers.py`, `alembic/versions/44a69bb2c5d7_add_chat_sessions_and_messages.py`, `tests/test_chat.py`  
   - Updated: `app/models/{__init__,enums,user,knowledge_base}.py`, `app/api/router.py`, `tests/test_models.py`, `tests/test_alembic_config.py`, `backend/README.md`, `PROJECT_LEDGER.md`

3. **Security**  
   - User identity from JWT only.  
   - Session list/get/delete/message filtered by `user_id`.  
   - Session create + message submit re-verify KB ownership.  
   - Cross-user / missing → uniform **404**. RAG failures → **502** (user message kept).

4. **Database / migrations**  
   - Revision **`44a69bb2c5d7`** (`add_chat_sessions_and_messages`); enum `chat_message_role`.  
   - Existing data preserved (additive tables only).

5. **Tests / validation (verified this task)**  
   - `uv run pytest` → **228 passed**, **1 skipped**  
   - Ruff check + format → **All checks passed**  
   - `alembic current` → **`44a69bb2c5d7 (head)`**  
   - Live OpenAI smoke → **skipped** (no API key; RAG mocked in HTTP tests)

6. **Limitations**  
   - No SSE/WebSocket streaming (**4.4.3**).  
   - No conversation memory / summarization.  
   - Upload→ingest still not auto-wired.

---

### 4.4.3 — Streaming Responses SSE (2026-11-28)

1. **What was implemented**  
   SSE endpoint `POST /api/v1/chat/sessions/{id}/messages/stream`; `stream_answer` / LLM `stream_answer_text` + post-stream citation extract; chat stream orchestration with disconnect-safe persistence. Non-streaming endpoint unchanged. **No** migration, WebSockets, memory, or frontend.

2. **Important files**  
   - Created: `app/services/chat_stream.py`, `tests/test_chat_stream.py`  
   - Updated: `app/rag/{llm,service,models,prompts,__init__}.py`, `app/api/routes/chat.py`, `tests/test_rag_generation.py`, `backend/README.md`, `PROJECT_LEDGER.md`

3. **SSE events** — `start` → `token`* → `citation`* → `complete` | `error`. Headers: `text/event-stream`, `Cache-Control: no-cache`, `X-Accel-Buffering: no`.

4. **Persistence**  
   - User message once before tokens.  
   - Assistant + citations only after successful completion.  
   - Disconnect/cancel/provider error → no assistant row; user message kept.

5. **Database / migrations** — none; Alembic head remains **`44a69bb2c5d7`**.

6. **Tests / validation (verified this task)**  
   - `uv run pytest` → **240 passed**, **1 skipped**  
   - Ruff check + format → **All checks passed**  
   - `alembic current` → **`44a69bb2c5d7 (head)`**

7. **Limitations**  
   - Citation extract is a second structured LLM call after the text stream.  
   - No WebSockets / conversation memory.

---

### 4.5.1 — Background Document Ingestion (2026-11-28)

1. **Goal**  
   Queue document extract→chunk→embed→persist after upload via Celery/Redis without blocking HTTP; expose processing status.

2. **Dependencies**  
   - `celery` + `redis` via `uv` (`pyproject.toml` / `uv.lock`).

3. **Infra**  
   - Docker Compose `redis:7-alpine` (`sumitrag-redis`, host `:6379`) alongside existing Postgres.  
   - Settings: `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`, `INGESTION_MAX_RETRIES`, `CELERY_TASK_ALWAYS_EAGER`.

4. **Worker**  
   - `app/workers/celery_app.py` + `app/workers/tasks/ingestion.py` (`ingest_document`).  
   - Task payload: document UUID only. Worker loads storage + DB; reuses `extract_stored_document` + `process_document_chunks`.  
   - Startup: `uv run celery -A app.workers.celery_app.celery_app worker --loglevel=INFO -Q sumitrag`.

5. **Claim / status**  
   - Atomic claim `pending`/`failed` → `processing` (increments `processing_attempts`).  
   - Success → `completed`; permanent failure → `failed` + safe `error_message`.  
   - Transient embedding errors → reset to `pending` + Celery retry (backoff); exhaustion → `failed`.  
   - Duplicate delivery / already `processing`/`completed` → skip (`IngestionSkipped`).

6. **API**  
   - Upload enqueues after successful persist; Redis failure leaves document `pending` (upload still 201).  
   - Document schemas include status + processing timestamps/attempts.  
   - `GET /api/v1/knowledge-bases/{kb_id}/documents/{doc_id}/status` (JWT + KB ownership; uniform 404).

7. **Migration**  
   - `86e30aa2fbfa` — `processing_started_at`, `processing_completed_at`, `processing_attempts`, `ix_documents_status`. Existing rows keep prior status; attempts default `0`.

8. **Files**  
   - `app/workers/**`, `services/ingestion_queue.py`, `services/ingestion_runner.py`, documents routes/schemas/model, migration, compose, config, README, `.env.example`, `tests/test_document_ingestion_worker.py` (+ upload enqueue mocks).

9. **Validation**  
   - **254 passed, 1 skipped**; Ruff check/format clean; Alembic head `86e30aa2fbfa` applied locally.  
   - Docker Redis smoke blocked (agent lacks docker.sock permission); compose config lists `db` + `redis`.

10. **Out of scope (honored)**  
    - Frontend, conversation memory, LangGraph, OCR, WebSockets, advanced orchestration.

---

### 5.1 — Frontend Foundation & Authentication (2026-11-28)

1. **Goal**  
   Scaffold Next.js UI and integrate with existing FastAPI auth (register/login/me/refresh/logout).

2. **Stack**  
   - Next.js **16.4.6** App Router, React 19, TypeScript, Tailwind CSS **4**, shadcn/ui (radix-nova).  
   - React Hook Form + Zod; Vitest + Testing Library.

3. **Auth integration**  
   - Access JWT in **memory** only (`token-store`); refresh via HttpOnly cookie + `credentials: "include"`.  
   - Central `apiRequest` with single-flight refresh on 401; no infinite retry loop.  
   - `AuthProvider` restores session via refresh → `/me`; `AuthGuard` / `GuestGuard` for routes.  
   - Register creates account then redirects to login (backend register does not issue tokens).

4. **UI**  
   - Light theme, indigo accents; login/register shells; dashboard welcome + empty KB/chat placeholders + disabled create CTA; user menu logout.  
   - No KB CRUD / upload / chat in this phase.

5. **Config**  
   - `frontend/.env.example` → `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`.  
   - Backend CORS already allows `localhost:3000` / `127.0.0.1:3000` — **unchanged**.

6. **Validation**  
   - Frontend: **23** Vitest tests passed; ESLint clean; `tsc --noEmit` clean; `next build` succeeded.  
   - Backend suite not re-run (no backend code changes).

7. **Out of scope (honored)**  
   - KB CRUD, document upload, chat UI, streaming, conversation memory, OCR.

---

### 5.2 — Knowledge Base Management UI (2026-11-28)

1. **Goal**  
   Full Knowledge Base CRUD UI against existing FastAPI endpoints.

2. **API client**  
   - `src/lib/api/knowledge-bases.ts` typed to backend schemas (`items/total/skip/limit`).  
   - Reuses `apiRequest` + Bearer auth + refresh behavior.

3. **UI**  
   - Dashboard paginated list; create/edit/delete dialogs; detail at `/dashboard/knowledge-bases/[id]`.  
   - Empty state, skeletons, toasts; 401 → logout + login redirect.  
   - Document count omitted (not in API response).

4. **Validation**  
   - Frontend: **42** Vitest tests; ESLint/typecheck/`next build` clean.

5. **Out of scope (honored)**  
   - Document upload, ingestion UI, chat, streaming, memory.

---

### 5.3 — Document Upload & Ingestion UI (2026-11-28)

1. **Goal**  
   Document list/upload/delete + ingestion status polling on KB detail.

2. **API**  
   - `src/lib/api/documents.ts` + `apiUploadFormData` (XHR multipart, no manual Content-Type).  
   - Client validation mirrors backend: PDF/DOCX/TXT/MD, 10 MiB max.

3. **UI**  
   - Drag-drop + file picker; progress bar; list with status badges; delete confirm.  
   - Poll status while `pending`/`processing`; stop on `completed`/`failed`; swallow poll network errors.  
   - No retry button (no re-enqueue API).

4. **Validation**  
   - Frontend: **61** Vitest tests; ESLint/typecheck/`next build` clean.

5. **Out of scope (honored)**  
   - Chat UI, streaming, memory, OCR, backend ingestion architecture changes.

---

### 5.4 — Chat UI & SSE Integration (2026-11-28)

1. **Goal**  
   Full chat workspace against existing FastAPI session + SSE streaming APIs.

2. **API / SSE**  
   - `src/lib/api/chat.ts` typed to backend chat schemas; session CRUD + non-stream send.  
   - `streamChatMessage` uses `fetch` + `ReadableStream` (POST + Bearer); refresh-once on 401.  
   - `src/lib/sse/parse-sse.ts` incremental parser (chunk-safe; flush on end).  
   - Events: `start`, `token`, `citation`, `complete`, `error`.

3. **UI**  
   - `/dashboard/chat`: KB select, new chat, session sidebar, delete confirm.  
   - Message bubbles (user/assistant), timestamps, copy assistant text, auto-scroll.  
   - Streaming caret; Stop cancels via `AbortController`; duplicate-submit lock.  
   - Citations list filename / chunk index / pages from backend metadata only.  
   - Empty / loading / error states; header + dashboard link to Chat.

4. **Validation**  
   - Frontend: **83** Vitest tests; ESLint/typecheck/`next build` clean.  
   - No backend code changes.

5. **Out of scope (honored)**  
   - Conversation memory/summarization, attachments, web search, regenerate/edit, backend changes.

---


## D. Technical Decisions Log

| Date | Decision | Reason | Status |
|---|---|---|---|
| 2026-11-26 | Use **uv** + Python **3.13+** for backend | Modern tooling; isolated toolchain from system Python | Active |
| 2026-11-26 | FastAPI **app factory** (`create_app`) | Testable apps with custom Settings; clean lifespan wiring | Active |
| 2026-11-26 | Version public API under **`/api/v1`** | Isolate future breaking changes; keep unversioned ops `/health` | Active |
| 2026-11-26 | Ruff as sole linter/formatter | Fast, replaces flake8/isort/black for this project | Active |
| 2026-11-26 | Docker **PostgreSQL 16 + pgvector** for app DB | Reproducible local DB with vector search; avoid dirtying host | Active |
| 2026-11-26 | Host map Docker Postgres to **5433** (not 5432) | System PostgreSQL 16 already owns 5432; leave it untouched | Active |
| 2026-11-26 | Do **not** install pgvector on system Postgres | Extension files missing; sudo/system change risk; prefer isolation | Active |
| 2026-11-26 | SQLAlchemy **2.0 async** + **asyncpg** | Native async FastAPI integration; typed ORM style | Active |
| 2026-11-26 | Alembic URL from **Settings**, not `alembic.ini` | Keep credentials out of VCS; single config source | Active |
| 2026-11-26 | Embedding schema: OpenAI **text-embedding-3-small**, **1536**, cosine | Fixed contract for `VECTOR(1536)`; change requires migration | Active |
| 2026-11-26 | Store documents as **storage_path**, not file bytes in DB | Keep DB lean; files belong in object/local storage later | Active |
| 2026-11-26 | Map ORM `chunk_metadata` → column `metadata` | Avoid SQLAlchemy Declarative reserved `metadata` attribute | Active |
| 2026-11-26 | Alembic downgrade **keeps** `vector` extension | Extension may be shared; dropping is unsafe | Active |
| 2026-11-26 | DB health returns generic 503 payload | Never leak credentials, connection strings, or stack traces | Active |
| 2026-11-26 | **bcrypt** + **PyJWT** for auth primitives | Hash passwords; sign access tokens without building routes yet | Active |
| 2026-11-26 | JWT `sub` = User UUID; `type=access` | Stable subject for dependencies; reject non-access tokens | Active |
| 2026-11-26 | Auth business logic in **`services/auth.py`** (no routes yet) | Keep handlers thin; reusable from tests and future APIs | Active |
| 2026-11-26 | Generic login error for missing user / bad password | Prevent email enumeration | Active |
| 2026-11-26 | `HTTPBearer` + `get_current_user` for protected routes | Centralize JWT → User resolution; trust only `sub` | Active |
| 2026-11-26 | Map auth service errors to 409/401/403 at route layer | Keep service transport-agnostic | Active |
| 2026-11-26 | Opaque refresh tokens hashed with **SHA-256** in DB | Steal DB ≠ steal usable refresh secrets | Active |
| 2026-11-26 | Refresh via **HttpOnly cookie** path `/api/v1/auth` | Keep refresh out of JS/JSON; limit cookie scope | Active |
| 2026-11-26 | Refresh **rotation + family revoke on reuse** | Detect theft / concurrent reuse | Active |
| 2026-11-26 | CSRF Origin allowlist for cookie auth POSTs | Block cross-site cookie misuse with CORS credentials | Active |
| 2026-11-26 | Logout revokes refresh only (no access JWT blacklist) | Stateless access tokens until expiry | Active |
| 2026-11-26 | KB queries always filter by **owner user_id** | Prevent cross-tenant reads/writes; uniform 404 | Active |
| 2026-11-26 | No migration for KB CRUD | Existing `knowledge_bases` schema already sufficient | Active |
| 2026-11-26 | Storage via **Protocol + LocalStorage**; key in `storage_path` | Decouple routes from FS; S3-ready without API rewrite | Active |
| 2026-11-26 | UUID storage keys; original name metadata-only | Prevent path traversal / overwrite / filename-as-path | Active |
| 2026-11-26 | Centralized upload validation (ext + MIME + magic) | Do not trust browser Content-Type alone | Active |
| 2026-11-26 | No migration for document upload | Existing `documents` columns already sufficient | Active |
| 2026-11-26 | Delete DB row before storage object | Prefer orphan blob over dangling metadata pointer | Active |
| 2026-11-26 | Extraction via **registry + per-format extractors** | Isolate PDF/DOCX/TXT/MD; S3-ready via storage keys only | Active |
| 2026-11-26 | **PyMuPDF** for PDF; **python-docx** for DOCX | Reliable text extract; no OCR in 4.3.1 | Active |
| 2026-11-26 | Image-only PDF raises explicit error | Avoid silent empty “success” without OCR | Active |
| 2026-11-26 | Storage `read_bytes` with max size | One bounded read for extractors; no arbitrary FS paths | Active |
| 2026-11-26 | Character chunking with soft boundaries | Simple, deterministic, citation-friendly before embeddings | Active |
| 2026-11-26 | Chunk offsets into `ExtractionResult.text` | Stable citation geometry independent of storage keys | Active |
| 2026-11-26 | Multi-page chunks expose `page_numbers` | Avoid wrong single-page citation when spanning | Active |
| 2026-11-26 | Chunk settings via Settings/env | No hardcoded size/overlap in call sites | Active |
| 2026-11-26 | Official **OpenAI** async SDK for embeddings | Provider protocol keeps swap path open | Active |
| 2026-11-26 | Embed first, then atomic chunk replace | Idempotent reprocess; failed embeds keep old rows | Active |
| 2026-11-26 | No migration for 4.3.3 | Existing `document_chunks` + VECTOR(1536) sufficient | Active |
| 2026-11-26 | App-level embedding retries (SDK max_retries=0) | Control backoff; don't retry auth/invalid requests | Active |
| 2026-11-27 | Retrieval uses pgvector **cosine distance** `<=>` | Match embedding metric; expose distance + `1-distance` similarity | Active |
| 2026-11-27 | Defer HNSW/IVFFlat until corpus grows | Filtered exact search OK for current/dev scale | Active |
| 2026-11-27 | Cast `<=>` result to Float in SQLAlchemy | Avoid pgvector Vector processor on distance floats | Active |
| 2026-11-27 | KB filter always; ownership at caller | Keep retrieval reusable for internal workers | Active |
| 2026-11-27 | Separate **LLM_MODEL** from embedding model | Chat ≠ embed; configurable via Settings | Active |
| 2026-11-27 | **tiktoken** `o200k_base` for RAG context budget | Accurate tokens for gpt-4o family; no char≈token assumption | Active |
| 2026-11-27 | Citations validated against packed context only | Never trust/invent LLM citation IDs or page numbers | Active |
| 2026-11-27 | No-context skips LLM call | Avoid cost/hallucination when retrieval empty | Active |
| 2026-11-27 | No migration for 4.4.1 | Service-layer only; no chat tables yet | Superseded by 4.4.2 |
| 2026-11-28 | Chat tables + HTTP compose `generate_answer` | Persist turns/citations; reuse RAG service | Active |
| 2026-11-28 | Uniform 404 for missing/unauthorized sessions | Avoid session existence leaks across users | Active |
| 2026-11-28 | Persist user message before RAG; 502 on failure | Keep user turn; do not invent assistant text | Active |
| 2026-11-28 | SSE stream text then citation extract call | Token UX without mid-stream JSON parsing | Active |
| 2026-11-28 | Persist assistant only on SSE `complete` | Avoid partial/incomplete assistant rows | Active |
| 2026-11-28 | Celery + Redis for upload ingestion | Keep HTTP fast; reuse extract/chunk/embed services | Active |
| 2026-11-28 | Enqueue by `document_id` only | Avoid large payloads; worker loads storage | Active |
| 2026-11-28 | Atomic status claim for processing | Safe duplicate task delivery; no double-embed races | Active |
| 2026-11-28 | Upload succeeds if Redis enqueue fails | Prefer orphan pending docs over failed uploads | Active |
| 2026-11-28 | Retryable embeds → `pending` + Celery retry | Recover transient provider errors without losing claim safety | Active |
| 2026-11-28 | Frontend in `frontend/` Next.js App Router | Separate from uv backend; standard SaaS split | Active |
| 2026-11-28 | Access token in memory; refresh cookie-only | Match FastAPI auth; avoid localStorage refresh | Active |
| 2026-11-28 | Keep backend CORS defaults for :3000 | Already correct for local Next.js | Active |
| 2026-11-28 | KB UI omits document count | Backend `KnowledgeBaseResponse` has no count field | Active |
| 2026-11-28 | Document upload via XHR FormData | Progress events; browser sets multipart boundary | Active |
| 2026-11-28 | No client ingestion retry button | Backend has no re-enqueue HTTP endpoint | Active |

---

## E. Database Schema History

### Extensions

| Extension | Version (verified) | How enabled |
|---|---|---|
| `vector` (pgvector) | **0.8.7** (Phase 2.4 DB check) | `docker/db/init/01-extensions.sql` on first boot **and** Alembic `e5f04a8313a2` upgrade |

### Alembic migrations

| Revision ID | Description | Notes |
|---|---|---|
| `e5f04a8313a2` | `add_core_models_and_pgvector` | Creates extension + four core tables. |
| `3e1e1bf857dd` | `add_refresh_tokens` | Adds `refresh_tokens` (hash-only). |
| `44a69bb2c5d7` | `add_chat_sessions_and_messages` | Adds `chat_sessions`, `chat_messages`, enum `chat_message_role`. |
| `86e30aa2fbfa` | `add_document_processing_fields` | **Current head**. Adds processing timestamps/attempts + `ix_documents_status`. |

### Models / tables

| Model | Table | Key columns / notes |
|---|---|---|
| `User` | `users` | UUID PK; unique indexed `email`; `hashed_password`; `is_active`; timestamps |
| `KnowledgeBase` | `knowledge_bases` | UUID PK; `user_id` FK → `users` CASCADE; name; description; timestamps |
| `Document` | `documents` | UUID PK; `knowledge_base_id` FK CASCADE; file meta + `storage_path`; `document_status` enum; `error_message`; `processing_*` timestamps/attempts; timestamps |
| `DocumentChunk` | `document_chunks` | UUID PK; `document_id` FK CASCADE; content; `chunk_index`; `page_number`; JSONB `metadata`; `embedding vector(1536)`; `created_at` |
| `RefreshToken` | `refresh_tokens` | UUID PK; `user_id` FK CASCADE; unique `token_hash`; `family_id`; `expires_at`; `revoked_at`; `replaced_by_token_id`; `created_at` |

### Relationships

- `User` 1—* `KnowledgeBase` (cascade delete-orphan, passive deletes)
- `KnowledgeBase` 1—* `Document` (same)
- `Document` 1—* `DocumentChunk` (same; ordered by `chunk_index`)
- `User` 1—* `RefreshToken` (cascade delete-orphan)
- `User` 1—* `ChatSession` (cascade delete-orphan)
- `KnowledgeBase` 1—* `ChatSession` (cascade on KB delete)
- `ChatSession` 1—* `ChatMessage` (cascade delete-orphan; ordered by `created_at`)

### Indexes & constraints

- `ix_users_email` (unique)
- `ix_knowledge_bases_user_id`
- `ix_documents_knowledge_base_id`
- `ix_documents_status`
- `ix_document_chunks_document_id`
- `uq_document_chunks_document_id_chunk_index`
- `ix_refresh_tokens_token_hash` (unique), `ix_refresh_tokens_user_id`, `ix_refresh_tokens_family_id`
- `ix_chat_sessions_user_id`, `ix_chat_sessions_knowledge_base_id`
- `ix_chat_messages_session_id`, `ix_chat_messages_created_at`
- Native enum type `document_status` (`pending` \| `processing` \| `completed` \| `failed`)
- Native enum type `chat_message_role` (`user` \| `assistant`)

### Not yet present

- Vector ANN indexes (HNSW / IVFFlat)
- Soft-delete columns
- Automatic upload→ingest worker wiring (service exists; not triggered yet)
- Conversation memory / summarization (SSE streaming shipped in 4.4.3)

---

## F. API Endpoints Registry

| Method | Endpoint | Purpose | Auth | Status |
|---|---|---|---|---|
| GET | `/` | Unversioned landing hint toward `/api/v1` | None | Implemented |
| GET | `/health` | Unversioned liveness (ops / LB) | None | Implemented |
| GET | `/api/v1/` | Versioned welcome | None | Implemented |
| GET | `/api/v1/health` | Versioned liveness | None | Implemented |
| GET | `/api/v1/health/db` | DB readiness (`SELECT 1`) | None | Implemented |
| POST | `/api/v1/auth/register` | Create user account | None | Implemented |
| POST | `/api/v1/auth/login` | Access JWT + set refresh cookie | None | Implemented |
| POST | `/api/v1/auth/refresh` | Rotate refresh; new access JWT | Refresh cookie + Origin | Implemented |
| POST | `/api/v1/auth/logout` | Revoke refresh; clear cookie | Refresh cookie + Origin | Implemented |
| GET | `/api/v1/auth/me` | Current user profile | Bearer JWT | Implemented |
| POST | `/api/v1/knowledge-bases` | Create KB | Bearer JWT | Implemented |
| GET | `/api/v1/knowledge-bases` | List own KBs (paginated) | Bearer JWT | Implemented |
| GET | `/api/v1/knowledge-bases/{id}` | Get own KB | Bearer JWT | Implemented |
| PATCH | `/api/v1/knowledge-bases/{id}` | Update own KB | Bearer JWT | Implemented |
| DELETE | `/api/v1/knowledge-bases/{id}` | Delete own KB | Bearer JWT | Implemented |
| POST | `/api/v1/knowledge-bases/{kb_id}/documents` | Upload document (multipart) | Bearer JWT | Implemented |
| GET | `/api/v1/knowledge-bases/{kb_id}/documents` | List KB documents (paginated) | Bearer JWT | Implemented |
| GET | `/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}` | Document metadata | Bearer JWT | Implemented |
| DELETE | `/api/v1/knowledge-bases/{kb_id}/documents/{doc_id}` | Delete document + stored file | Bearer JWT | Implemented |
| POST | `/api/v1/chat/sessions` | Create chat session for owned KB | Bearer JWT | Implemented |
| GET | `/api/v1/chat/sessions` | List own sessions (paginated) | Bearer JWT | Implemented |
| GET | `/api/v1/chat/sessions/{id}` | Session + paginated messages | Bearer JWT | Implemented |
| DELETE | `/api/v1/chat/sessions/{id}` | Delete session + messages | Bearer JWT | Implemented |
| POST | `/api/v1/chat/sessions/{id}/messages` | User message → RAG → assistant | Bearer JWT | Implemented |
| POST | `/api/v1/chat/sessions/{id}/messages/stream` | Same turn via SSE tokens | Bearer JWT | Implemented |
| — | `/docs`, `/redoc` | OpenAPI UIs (FastAPI default) | None | Available |

Text extraction → chunking → embedding persistence → vector search (4.3.1–4.3.4) are service-layer only — no ingestion/search HTTP or RAG chat yet.

---

## G. Dependencies Registry

Versions from `uv pip list` / `pyproject.toml` as of **2026-11-26** (verified).

### Runtime

| Package | Version | Purpose |
|---|---|---|
| fastapi | 0.165.0 | HTTP API framework |
| uvicorn | 0.54.0 | ASGI server |
| pydantic | 2.14.4 | Data validation (via FastAPI) |
| pydantic-settings | 2.16.3 | Env-based Settings |
| sqlalchemy | 2.1.9 | Async ORM |
| asyncpg | 0.32.0 | PostgreSQL async driver |
| alembic | 1.20.1 | Schema migrations |
| pgvector | 0.5.1 | SQLAlchemy `Vector` type (Python) |
| bcrypt | 5.0.0 | Password hashing |
| PyJWT | 2.15.1 | JWT access tokens |
| email-validator | 2.4.0 | Pydantic `EmailStr` for auth schemas |
| python-multipart | 0.0.34 | Multipart form uploads (`UploadFile`) |
| pymupdf | 2.2 | PDF text extraction |
| python-docx | 1.2.0 | DOCX paragraph/table extraction |
| openai | 3.60.0 | Async OpenAI embeddings SDK |

### Dev

| Package | Version | Purpose |
|---|---|---|
| pytest | 9.2.0 | Test runner |
| pytest-asyncio | 1.5.0 | Async tests |
| httpx | 0.28.1 | TestClient transport |
| ruff | 0.17.6 | Lint + format |

### Infrastructure (not Python packages)

| Component | Detail |
|---|---|
| Docker image | `pgvector/pgvector:pg16` |
| Container name | `sumitrag-db` |
| pgvector extension | 0.8.7 (DB) |

---

## H. Testing and Quality

### Latest verification — Phase 5.4 frontend (2026-11-28) — **verified**

| Check | Result |
|---|---|
| `npm test` (frontend) | **83 passed** |
| `npm run lint` | **Clean** |
| `npm run typecheck` | **Clean** |
| `npm run build` | **Succeeded** (`/dashboard/chat` routed) |
| Backend suite | **Not re-run** (no backend code changes) |
| Secrets staged | **No** (`.env` not committed) |

### Prior verification — Phase 4.4.3 (2026-11-28) — **verified**

| Check | Result |
|---|---|
| `uv run pytest` | **240 passed**, **1 skipped** |
| `uv run ruff check app tests` | **All checks passed** |
| `uv run ruff format --check app tests` | **All checks passed** |
| `uv run alembic current` | **`44a69bb2c5d7 (head)`** (unchanged) |
| Live OpenAI smoke | **Skipped** (streaming mocked; no API key) |
| Secrets staged | **No** (`.env` not committed) |

### Prior verification — Phase 4.4.2 (2026-11-28) — **verified**

| Check | Result |
|---|---|
| `uv run pytest` | **228 passed**, **1 skipped** |
| `uv run ruff check app tests` | **All checks passed** |
| `uv run ruff format --check app tests` | **All checks passed** |
| `uv run alembic current` | **`44a69bb2c5d7 (head)`** |
| Live OpenAI smoke | **Skipped** (RAG mocked; no API key) |
| Secrets staged | **No** (`.env` not committed) |

### Prior verification — Phase 4.4.1 (2026-11-27) — **verified**

| Check | Result |
|---|---|
| `uv run pytest` | **209 passed**, **1 skipped** |
| `uv run ruff check app tests` | **All checks passed** |
| `uv run ruff format --check app tests` | **All checks passed** |
| `uv run alembic current` | **`3e1e1bf857dd (head)`** (unchanged) |
| Live OpenAI RAG smoke | **Skipped** (`OPENAI_API_KEY` empty) |
| Secrets staged | **No** (`.env` not committed) |

### Prior verification — Phase 4.3.4 (2026-11-27) — **verified**

| Check | Result |
|---|---|
| `uv run pytest` | **183 passed** |
| `uv run ruff format --check` + `ruff check` | **All checks passed** |
| `alembic current` | **`3e1e1bf857dd (head)`** (no new migration) |
| Live OpenAI smoke | **Skipped** — `OPENAI_API_KEY` empty |

### Phase 4.3.3 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **174 passed** |
| `uv run ruff format` + `ruff check` | **All checks passed** |
| `alembic current` | **`3e1e1bf857dd (head)`** (no new migration) |
| Live OpenAI smoke | **Skipped** — `OPENAI_API_KEY` empty |

### Phase 4.3.2 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **157 passed**, 1 warning |
| `uv run ruff format --check` + `ruff check` | **All checks passed** |
| Extraction + chunking tests | Included in full suite |

### Phase 4.3.1 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **140 passed**, 1 warning |
| `uv run ruff format` + `ruff check` | **All checks passed** |
| Live upload smoke | upload/list/get/delete still **201/200/200/204** |
| Live extract smoke | stored TXT extracted via `extract_stored_document` |

### Phase 4.2 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **127 passed**, 1 warning |
| `uv run ruff format --check` + `ruff check` | **All checks passed** |
| `alembic current` | **`3e1e1bf857dd (head)`** (no new migration) |
| Live upload smoke | PDF/MD/TXT/DOCX **201**; list/get OK; delete **204** + file removed |
| Live two-user isolation | Other user get/upload/delete → **404** |
| Reject smoke | PNG **415**; empty **422** |

### Phase 4.1 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **101 passed**, 1 warning |
| `uv run ruff check app tests` | **All checks passed** |
| `alembic current` | **`3e1e1bf857dd (head)`** (no new migration) |
| Live two-user smoke | A create/list OK; B get A's KB → **404**; `/docs` **200** |

### Phase 3.4 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **84 passed** |
| Live smoke | login → refresh → logout |
| `alembic current` | `3e1e1bf857dd` |

### Phase 3.3 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **69 passed** |
| Live auth smoke | register / login / me / docs 200 |

### Phase 3.2 verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **54 passed** |
| `uv run ruff check app tests` | **All checks passed** |
| Auth HTTP endpoints | Not yet implemented |

### Ledger-init verification (2026-11-26) — historical

| Check | Result |
|---|---|
| `uv run pytest` | **34 passed** (pre–Phase 3) |
| `uv run ruff check app tests` | **All checks passed** |
| `uv run alembic current` | **`e5f04a8313a2 (head)`** |
| Live DB health pytest | **Passed** |

### Historical reported counts (prior sessions)

| After step | Reported pytest | Notes |
|---|---|---|
| Early Phase 1 / logging | ~11–12 | Reported |
| After 2.1 port 5433 | 12 | Reported |
| After 2.2 | 17 | Reported |
| After 2.3 | 21 | Reported |
| After 2.4 | **31** | Reported |
| After 2.5 | **34** | Reported; **re-verified** at ledger init |
| After 3.1 | **41** | Reported |
| After 3.2 | **54** | Verified |
| After 3.3 | **69** | Verified |
| After 3.4 | **84** | Verified |
| After 4.1 | **101** | Verified |
| After 4.2 | **127** | Verified |
| After 4.3.1 | **140** | Verified |
| After 4.3.2 | **157** | Verified |
| After 4.3.3 | **174** | Verified |
| After 4.3.4 | **183** | Verified |
| After 4.4.1 | **209** (+1 skipped) | Verified |
| After 4.4.2 | **228** (+1 skipped) | Verified |
| After 4.4.3 | **240** (+1 skipped) | Verified |
| After 4.5.1 | **254** (+1 skipped) | **Verified** this task |

Always treat “reported” as historical unless re-run in the current task.

---

## I. Pending Tasks and Blockers

### Next recommended step

1. Later-phase product work (pick one): conversation memory/summarization; OCR; S3 storage; retrieval ANN (HNSW).  
2. Optional polish: auth Phase 3.5 docs review; storage orphan cleanup job.

### Known issues / gaps

| Item | Severity | Notes |
|---|---|---|
| No project-root README / PRD | Docs | Ledger + `backend/README.md` only |
| Docker socket often inaccessible to agent | Env | User may need `docker` group / local compose; Redis smoke skipped this task |
| No vector ANN index | Performance | Fine for empty/dev; needed before large retrieval |
| OpenAI live smoke not run here | Env | Set `OPENAI_API_KEY` to validate provider |
| Starlette/httpx2 TestClient cookie quirks | Low | Refresh tests use domain-aware cookie helper |
| No access-token blacklist / password reset / OAuth | Expected | Deferred beyond Phase 3.4 |
| KB cascade delete leaves storage orphans | Medium | Track for cleanup job / Phase 4.3+ |
| Local FS + DB not atomic | Expected | Compensating cleanup implemented for upload path |

### Blockers

- None.

---

## J. Change History

| Date | Summary |
|---|---|
| 2026-11-26 | Environment check; uv toolchain; empty `SumitRag` workspace prepared |
| 2026-11-26 | **Phase 1**: FastAPI foundation, modular layout, versioning, factory, Ruff, logging/middleware |
| 2026-11-26 | **Phase 2.1**: Docker Postgres + pgvector; later remapped host port **5433** vs system 5432 |
| 2026-11-26 | **Phase 2.2**: SQLAlchemy 2.0 async engine/session/`get_db`/lifespan |
| 2026-11-26 | **Phase 2.3**: Alembic async migrations via Settings |
| 2026-11-26 | **Phase 2.4**: Core models + migration `e5f04a8313a2`; pgvector 0.8.7 / VECTOR(1536) verified |
| 2026-11-26 | **Phase 2.5**: `GET /api/v1/health/db`; Phase 2 foundation complete (34 tests) |
| 2026-11-26 | **Ledger created** (`PROJECT_LEDGER.md`); codebase + pytest/ruff/alembic re-verified |
| 2026-11-26 | **Phase 3.1**: bcrypt + PyJWT; `app/core/security.py`; Settings auth fields; 41 tests (reported) |
| 2026-11-26 | **Phase 3.2**: `schemas/auth.py` + `services/auth.py`; email-validator; **54 tests verified**; no auth routes yet |
| 2026-11-26 | **Phase 3.3 started**: auth routes + `get_current_user` in progress |
| 2026-11-26 | **Phase 3.3 complete**: `/auth/register|login|me`; **69 tests**; live smoke + `/docs` verified |
| 2026-11-26 | **Phase 3.4 started**: refresh-token lifecycle (opaque tokens, rotation, logout) |
| 2026-11-26 | **Phase 3.4 complete**: migration `3e1e1bf857dd`; refresh/logout; **84 tests**; live cookie smoke verified |
| 2026-11-26 | **Phase 4.1 started**: Knowledge Base CRUD (reuse existing model; no migration expected) |
| 2026-11-26 | **Phase 4.1 complete**: owner-scoped KB CRUD; **101 tests**; two-user isolation smoke verified |
| 2026-11-26 | **Phase 4.2 started**: document upload/storage abstraction; reuse Document.storage_path as storage key; no parsing |
| 2026-11-26 | **Phase 4.2 complete**: local storage + document APIs; **127 tests**; live upload/isolation smoke verified; no migration |
| 2026-11-26 | **Phase 4.3.1 started**: document text extraction layer (PDF/DOCX/TXT/MD); no chunking/embeddings/OCR |
| 2026-11-26 | **Phase 4.3.1 complete**: PyMuPDF + python-docx extractors; storage `read_bytes`; **140 tests**; live extract smoke verified |
| 2026-11-26 | **Phase 4.3.2 started**: character-based chunking from ExtractionResult; Settings for size/overlap/min; no embeddings |
| 2026-11-26 | **Phase 4.3.2 complete**: CharacterChunker + TextChunk metadata; **157 tests**; no migration |
| 2026-11-26 | **Phase 4.3.3 started**: OpenAI embeddings + pgvector chunk persistence; reuse DocumentChunk; no migration expected |
| 2026-11-26 | **Phase 4.3.3 complete**: openai SDK; batch embed + atomic persist; **174 tests**; live OpenAI smoke skipped (no key) |
| 2026-11-27 | **Phase 4.3.4 started**: KB-scoped pgvector cosine retrieval service; reuse embedding provider; no chat/LLM |
| 2026-11-27 | **Phase 4.3.4 complete**: `search_knowledge_base`; distance/similarity scores; **183 tests**; no ANN migration |
| 2026-11-27 | **Phase 4.4.1 started**: RAG answer generation service (context + LLM + citations); no chat HTTP |
| 2026-11-27 | **Phase 4.4.1 complete**: `generate_answer`; tiktoken context; grounded `gpt-4o-mini`; **209 tests** (+1 skip); no migration |
| 2026-11-28 | **Phase 4.4.2 started**: chat sessions/messages models + authenticated HTTP APIs |
| 2026-11-28 | **Phase 4.4.2 complete**: migration `44a69bb2c5d7`; chat CRUD + RAG messages; **228 tests** (+1 skip) |
| 2026-11-28 | **Phase 4.4.3 started**: SSE streaming chat responses |
| 2026-11-28 | **Phase 4.4.3 complete**: `/messages/stream` SSE; stream_answer + citation extract; **240 tests** (+1 skip); no migration |
| 2026-11-28 | **Phase 4.5.1 started**: Celery/Redis background document ingestion |
| 2026-11-28 | **Phase 4.5.1 complete**: migration `86e30aa2fbfa`; upload enqueue + status API; **254 tests** (+1 skip) |
| 2026-11-28 | **Phase 5.1 started**: Next.js frontend foundation & authentication |
| 2026-11-28 | **Phase 5.1 complete**: `frontend/` Next.js auth + dashboard; **23** Vitest tests; build/lint/typecheck clean |
| 2026-11-28 | **Phase 5.2 started**: Knowledge Base management UI |
| 2026-11-28 | **Phase 5.2 complete**: KB list/create/edit/delete/detail UI; **42** Vitest tests |
| 2026-11-28 | **Phase 5.3 started**: Document upload & ingestion UI |
| 2026-11-28 | **Phase 5.3 complete**: document upload/list/status/delete UI; **61** Vitest tests |
| 2026-11-28 | **Phase 5.4 started**: Chat UI & SSE integration |
| 2026-11-28 | **Phase 5.4 complete**: chat workspace + SSE/citations; **83** Vitest tests; commit `7fd6dfe` pushed to `origin/main` |

---

## Ledger maintenance rules (mandatory)

1. Read this file before starting any development step.
2. Implement only the requested scope.
3. Run relevant tests/validation.
4. Update this ledger after success (or mark `[~]` / `[!]` on failure).
5. Mark a step `[x]` only when implementation **and** required validation succeed.
6. Record files, deps, decisions, migration IDs, and test results.
7. Never silently overwrite historical decisions — append new rows.
8. Never store secrets here.
9. Mention the ledger update in the completion summary of each task.
