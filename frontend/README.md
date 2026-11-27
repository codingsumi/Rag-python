# SumitRag Frontend

Next.js App Router UI for SumitRag (Phase 5.1: foundation & authentication).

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

## Routes

| Path | Access |
|------|--------|
| `/` | Redirects to dashboard or login |
| `/login` | Guest |
| `/register` | Guest |
| `/dashboard` | Authenticated |

Knowledge Base CRUD, document upload, and chat UI are **out of scope** for Phase 5.1.
