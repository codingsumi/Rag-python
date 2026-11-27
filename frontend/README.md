# SumitRag Frontend

Next.js App Router UI for SumitRag (Phases 5.1–5.4).

## Stack

- Next.js 16 (App Router) + TypeScript
- Tailwind CSS v4 + shadcn/ui
- React Hook Form + Zod
- Vitest + Testing Library

## Setup

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open [http://localhost:3000](http://localhost:3000). The FastAPI backend should run on `http://localhost:8000` (default `NEXT_PUBLIC_API_BASE_URL`).

Backend CORS already allows `http://localhost:3000` and `http://127.0.0.1:3000`.

## Scripts

| Command | Description |
|---------|-------------|
| `npm run dev` | Dev server |
| `npm run build` | Production build |
| `npm run start` | Serve production build |
| `npm run lint` | ESLint |
| `npm run typecheck` | `tsc --noEmit` |
| `npm test` | Vitest |

## Auth model

- **Access token:** returned by `/api/v1/auth/login` and `/refresh`; held **in memory** only.
- **Refresh token:** HttpOnly cookie set by the backend (`path=/api/v1/auth`); browser sends it with `credentials: "include"` on refresh/logout.
- Session restore on load: call refresh → `/me`.
- 401 on authenticated requests: single shared refresh attempt, then retry once (no infinite loop).

## Knowledge bases

Dashboard lists owned knowledge bases via `/api/v1/knowledge-bases` with pagination, create/edit/delete dialogs, and a detail page.

## Documents & ingestion

On `/dashboard/knowledge-bases/[id]`:

- Upload PDF / DOCX / TXT / MD (max 10 MiB) via drag-and-drop or file picker
- Multipart upload with progress (XHR); list/delete documents
- Poll `.../documents/{id}/status` while status is `pending` or `processing`
- Show Pending / Processing / Completed / Failed badges and safe failure messages

There is no client “retry ingestion” action — the backend has no re-enqueue HTTP endpoint.

## Chat & SSE

On `/dashboard/chat`:

- Knowledge Base selector + new chat
- Session history sidebar (open / delete with confirmation)
- User/assistant bubbles with timestamps and copy-to-clipboard for assistant text
- Streaming answers via `POST .../messages/stream` (fetch + `AbortController`, not `EventSource`)
- Incremental SSE parser for `start` / `token` / `citation` / `complete` / `error`
- Citations rendered from backend metadata only (filename, chunk index, pages)
- Stop generation, duplicate-submit lock, Bearer auth with refresh-before-retry on 401

## Routes

| Path | Access |
|------|--------|
| `/` | Redirects to dashboard or login |
| `/login` | Guest |
| `/register` | Guest |
| `/dashboard` | Authenticated KB list |
| `/dashboard/knowledge-bases/[id]` | Authenticated KB detail + documents |
| `/dashboard/chat` | Authenticated chat workspace |
