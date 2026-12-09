# TECHNICAL_ARCHITECTURE.md — STUDYFORGE AI

## 1. System Overview
STUDYFORGE AI uses a cleanly separated two-tier architecture:
- **Frontend (`frontend/`)**: Next.js (App Router, React 19, TypeScript), Tailwind CSS v4, Framer Motion, Lucide Icons, TanStack Query, React Hook Form + Zod, Sonner toasts.
- **Backend (`backend/`)**: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async/sync sessions), Alembic migrations, Argon2id (`argon2-cffi`), PyMuPDF (`pymupdf`), `youtube-transcript-api`, `httpx` + `beautifulsoup4` for public webpage extraction.
- **Database & Cache**: SQLite (local dev zero-config default) / PostgreSQL (production via Docker Compose) + optional Redis (background queue & rate limiting, with an in-process async worker fallback for seamless local runs).

---

## 2. Folder Structure (Feature-Based Modular Architecture)

```text
studyforge-ai/
├── frontend/
│   ├── src/
│   │   ├── app/                      # Next.js App Router pages & layouts
│   │   │   ├── (public)/             # /, /features, /how-it-works, /pricing, /faq, /terms, /privacy
│   │   │   ├── (auth)/               # /login, /register, /forgot-password, /reset-password, /verify-email
│   │   │   └── dashboard/            # Protected authenticated application routes
│   │   ├── features/                 # Feature-scoped components, hooks, schemas, API clients
│   │   │   ├── auth/
│   │   │   ├── dashboard/
│   │   │   ├── courses/
│   │   │   ├── builder/
│   │   │   ├── lessons/
│   │   │   ├── notes/
│   │   │   ├── quizzes/
│   │   │   ├── placement/
│   │   │   ├── planner/
│   │   │   ├── roadmaps/
│   │   │   ├── reviews/
│   │   │   ├── tutor/
│   │   │   ├── community/
│   │   │   ├── analytics/
│   │   │   └── settings/
│   │   ├── shared/                   # Reusable UI primitives, layouts, theme provider, api client
│   │   └── lib/                      # Auth context, formatters, constants
├── backend/
│   ├── alembic/                      # Database migration scripts
│   ├── app/
│   │   ├── core/                     # Config, security, database, logging, exceptions, rate limit, SSRF guard
│   │   ├── ai/                       # Provider abstraction (Cloud/Ollama/Mock), structured schemas, RAG embeddings
│   │   ├── ingestion/                # YouTube metadata/transcripts, PDF (PyMuPDF), public URLs, raw text
│   │   ├── workers/                  # 13-stage course generation orchestrator with checkpoint recovery
│   │   ├── modules/                  # Feature-based domain modules (router, service, repository, schemas, models)
│   │   │   ├── auth/
│   │   │   ├── users/
│   │   │   ├── dashboard/
│   │   │   ├── courses/
│   │   │   ├── lessons/
│   │   │   ├── notes/
│   │   │   ├── quizzes/
│   │   │   ├── placement/
│   │   │   ├── planner/
│   │   │   ├── roadmaps/
│   │   │   ├── reviews/
│   │   │   ├── tutor/
│   │   │   ├── community/
│   │   │   ├── analytics/
│   │   │   └── usage/
│   │   └── main.py                   # FastAPI application entrypoint, middleware, OpenAPI setup
│   └── tests/                        # Unit, integration, security, and workflow tests
├── docker-compose.yml
├── .env.example
└── README.md
```

---

## 3. API Architecture & Standard Envelope
All endpoints are mounted under `/api/v1/*` and return a consistent envelope:

```json
{
  "success": true,
  "message": "Courses retrieved successfully",
  "data": { ... },
  "request_id": "req_01J..."
}
```
Errors use the matching error envelope with appropriate HTTP status codes (`400`, `401`, `403`, `404`, `409`, `413`, `422`, `429`, `500`, `503`):
```json
{
  "success": false,
  "message": "Validation failed",
  "error": {
    "code": "VALIDATION_ERROR",
    "details": [...]
  },
  "request_id": "req_01J..."
}
```

### Route Namespaces
- `/api/v1/auth/*` — Register, login, logout, refresh, verify email, password reset, Google/GitHub/X OAuth, 2FA TOTP, current session.
- `/api/v1/users/*` — Profile, preferences, active sessions, account deletion.
- `/api/v1/dashboard/*` — Aggregated database-backed overview metrics, today's tasks, due reviews, recent activity.
- `/api/v1/courses/*` — Source inspection/validation, generation jobs (start, status, pause, resume, retry, cancel), course CRUD, publish/unpublish.
- `/api/v1/lessons/*` — Lesson detail, completion toggle, source navigation, related lessons.
- `/api/v1/placement-tests/*` — Generate/fetch course placement test, submit answers, compute mastery & skip recommendations.
- `/api/v1/notes/*` — AI & user notes CRUD, pin, search, export, timestamped notes CRUD.
- `/api/v1/quizzes/*` — Fetch lesson quiz (without answer keys), submit attempt (deterministic + rubric grading), attempt history.
- `/api/v1/planner/*` — Study plans, confirm overwrite, generate schedule (30/60/90/120 min), task status & rescheduling.
- `/api/v1/roadmaps/*` — Curated & custom roadmaps, enroll, progress tracking, reorder stages.
- `/api/v1/reviews/*` — Due spaced-repetition flashcards, review submission (SM-2 intervals), review history.
- `/api/v1/tutor/*` — RAG chat conversations, chunk indexing, cited responses.
- `/api/v1/community/*` — Public course directory, category filters, preview, join/fork/save, abuse reports.
- `/api/v1/analytics/*` & `/api/v1/usage/*` — Learning analytics trends and AI token usage telemetry.

---

## 4. AI Provider Abstraction & RAG Pipeline
- **Providers (`app/ai/providers.py`)**:
  - `OpenAICompatibleProvider` (supports OpenAI, Groq, OpenRouter, NVIDIA NIM, or any OpenAI-compatible endpoint via `AI_BASE_URL` & `AI_API_KEY`).
  - `GeminiProvider` (via Google Gemini REST API when `GEMINI_API_KEY` is configured).
  - `OllamaProvider` (local models via `OLLAMA_BASE_URL`).
  - `MockAIProvider` (explicitly labeled development fallback when no external key is configured — deterministically generates structured course outlines, lessons, notes, quizzes, and grounded tutor responses from the actual extracted transcript/text so end-to-end flows remain 100% functional without fabricating success on invalid inputs).
- **RAG Pipeline (`app/ai/rag.py`)**:
  1. Split extracted source/lesson content into overlapping chunks (`~600 chars`, `100 chars` overlap) preserving source timestamps/sections.
  2. Generate embeddings (provider embedding API or deterministic normalized local TF-IDF/hash dense vectors in mock/offline mode).
  3. Store in `document_chunks` with metadata (`course_id`, `lesson_id`, `timestamp_sec`, `source_label`).
  4. Retrieve top-K chunks via cosine similarity scoped strictly to the requested course/lesson and user authorization.
  5. Prompt the LLM to answer *only* from retrieved context and attach verified chunk citations (`never invent citations`).

---

## 5. Security & Reliability Controls
- **Passwords**: Argon2id hashing (`argon2-cffi`).
- **Sessions**: Server-side opaque session records in `sessions` + signed `HttpOnly`, `SameSite=Lax`, `Secure` (in HTTPS/prod) cookies + CSRF token verification on state-changing requests.
- **Upload Security**: Max 20 MB PDF limit, `%PDF-` magic-byte header verification, filename sanitization, PyMuPDF safe text extraction.
- **SSRF Protection**: Reject non-HTTP(S) schemes, resolve DNS, and block private/loopback/link-local/reserved IPv4 & IPv6 ranges before fetching any public webpage URL, with strict timeout and redirect re-validation.
- **Rate Limiting**: Sliding-window rate limiter (Redis-backed or in-memory) on login, register, password reset, AI generation, and tutor endpoints.
- **Job Recovery**: Every completed stage of the 13-stage generation pipeline commits to SQLAlchemy and updates `generation_jobs.checkpoint_data` so pause/retry/resume never duplicates already-created modules or lessons.
