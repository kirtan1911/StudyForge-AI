# DEVELOPMENT_ROADMAP.md — STUDYFORGE AI

## Execution Plan & Verification Milestones

### Stage 1: Reference Research & Technical Specifications (Completed)
- Inspect public reference UX (`https://www.courseit.xyz/`) and engineering standards (`Project-Requirement-Guidence`).
- Produce `PRODUCT_REQUIREMENTS.md`, `UI_DESIGN_SYSTEM.md`, `TECHNICAL_ARCHITECTURE.md`, `DATABASE_DESIGN.md`, and `DEVELOPMENT_ROADMAP.md`.

### Stage 2: Architecture, Tooling & Database Foundation
- Scaffold `backend/` (FastAPI + SQLAlchemy + Alembic + Pydantic + Pytest) and `frontend/` (Next.js App Router + TypeScript + Tailwind + Framer Motion + TanStack Query + React Hook Form + Zod + Sonner).
- Implement database models for all 35 normalized entities, Alembic initial migration, and health endpoints (`/health`, `/api/v1/health`).

### Stage 3: Authentication & User Management
- Argon2id password hashing, HttpOnly/SameSite session cookies, CSRF validation, rate limiting.
- Registration, Login, Logout, Email verification, Password reset, Google/GitHub/X OAuth endpoints, TOTP 2FA setup/verify, Profile & Account deletion.

### Stage 4: Public Website & Authenticated Dashboard Shell
- Build public pages (`/`, `/features`, `/how-it-works`, `/pricing`, `/faq`, `/terms`, `/privacy`, `/login`, `/register`) with interactive showcases, light/dark themes, and SEO metadata (`robots.txt`, `sitemap.xml`).
- Build `/dashboard` layout shell and database-backed overview with zero fabricated stats and welcoming empty state.

### Stage 5: Content Ingestion & 13-Stage AI Course Generator
- YouTube URL/playlist validator & transcript extractor, PyMuPDF PDF upload with magic-byte validation, SSRF-guarded webpage extractor, raw text ingestion.
- 13-stage resumable background pipeline (`generation_jobs`) with pause/retry/cancel/resume, real-time progress polling, and OpenAI-compatible/Gemini/Ollama/Mock AI provider layer.

### Stage 6: Intelligent Learning Engine (Placement, Lessons, Notes, Quizzes, Reviews)
- Placement test generator, diagnostic evaluation, and lesson skipping.
- Distraction-free lesson viewer (Video/Article toggle, timestamps, source references, progress tracking).
- Structured & timestamped notes with debounced autosave and export.
- Multi-type quizzes (MCQ, True/False, Short Answer, Conceptual) with deterministic + rubric grading and moment replay.
- Spaced-repetition review cards (SM-2 scheduling).

### Stage 7: Daily Study Planner, Learning Roadmaps, RAG AI Tutor, Community & Analytics
- Study planner (30/60/90/120 min, overwrite confirmation, task completion, manual rescheduling).
- Curated & custom multi-course roadmaps.
- Course-aware RAG AI tutor backed by `document_chunks` vector similarity & strict grounded citations.
- Community course publishing, browsing, saving, joining, reporting.
- Learning analytics & AI token usage dashboard.

### Stage 8: Automated Testing, End-to-End Verification & Deployment
- Backend Pytest suite (auth, authz, SSRF/upload security, AI service, 13-stage generator, quiz grading, planner, placement).
- Frontend Vitest/component tests + production Next.js build check.
- Live browser end-to-end verification across registration, dashboard, course creation, lesson, notes, quiz, AI tutor, planner, logout/login persistence.
- Dockerfiles, `docker-compose.yml`, `.env.example`, and comprehensive `README.md`.
