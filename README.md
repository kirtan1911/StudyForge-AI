<div align="center">

# STUDYFORGE AI

### *"Turn Any Learning Resource Into Your Personal AI Course."*

A full-stack, AI-powered personalized learning platform that transforms YouTube videos, YouTube playlists, PDF documents, webpages, and raw notes into structured interactive courses, timestamped lessons, flashcards, adaptive quizzes, and a citation-grounded AI tutor.

![Next.js](https://img.shields.io/badge/Next.js-15-000000?style=for-the-badge&logo=nextdotjs)
![React](https://img.shields.io/badge/React-19-20232A?style=for-the-badge&logo=react&logoColor=61DAFB)
![TypeScript](https://img.shields.io/badge/TypeScript-5.7-3178C6?style=for-the-badge&logo=typescript&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![SQLAlchemy](https://img.shields.io/badge/SQLAlchemy-2.0-D71F00?style=for-the-badge)

</div>

---

## Table of Contents

- [Core Capabilities](#core-capabilities)
- [Architecture Overview](#architecture-overview)
- [Tech Stack](#tech-stack)
- [Security & Hardening](#security--hardening)
- [Project Structure](#project-structure)
- [Local Development Setup](#local-development-setup)
- [Environment Configuration (AI & OAuth)](#environment-configuration-ai--oauth)
- [Docker Compose Deployment](#docker-compose-deployment)
- [Automated Testing](#automated-testing)
- [Documentation](#documentation)

---

## Core Capabilities

| Capability | Description |
| :--- | :--- |
| **Multi-Source Course Generator** | 13-stage resumable pipeline converting YouTube videos/playlists (with multi-language transcript fallback), PDFs (PyMuPDF), public webpages, or raw text into modules, lessons, concepts, notes, quizzes, and placement tests. Supports pause, resume, retry, cancel, and idempotency keys. |
| **Placement Diagnostics** | Adaptive pre-assessment that identifies concepts you already know, skips redundant lessons, and recalculates remaining study hours. |
| **Distraction-Free Lesson Player** | Video/Article mode toggle, verified transcript timestamps (never fabricated), learning objectives, simple & detailed explanations, worked examples, and key takeaways. |
| **AI & Personal Study Notes** | Structured AI-generated notes alongside personal notes with debounced autosave, pinning, search filtering, and Markdown export. |
| **Multi-Format Quizzes** | Objective deterministic grading for MCQ and True/False plus AI rubric-based evaluation for Short Answer and Conceptual responses. |
| **Course-Aware RAG AI Tutor** | Vector/chunk retrieval over indexed `document_chunks` with verified source citations and pluggable AI providers (`gemini`, `openai_compatible`, `ollama`, or development `mock`). |
| **Daily Study Planner & Roadmaps** | 30/60/90/120-minute daily study schedules, manual date rescheduling, and curated/custom multi-stage learning roadmaps. |
| **Spaced Repetition Reviews** | Built-in SM-2 flashcard review scheduler tied to lesson concepts and personal study progress. |
| **Community & Telemetry** | Publish, browse, join, save, or report community courses alongside real database-backed progress analytics and AI token usage telemetry. |

---

## Architecture Overview

```mermaid
flowchart LR
    U["Browser / Next.js 15 App Router"] -->|"REST + Cookies + X-CSRF-Token"| API["FastAPI Backend (/api/v1)"]
    API --> AUTH["Auth & Security (Argon2id, OAuth, TOTP, Rate Limit)"]
    API --> PIPE["13-Stage Course Pipeline + Ingestion"]
    API --> RAG["RAG Tutor & Rubric Evaluator"]
    PIPE --> AI["AI Providers (Gemini / OpenAI-Compatible / Ollama / Mock)"]
    RAG --> AI
    PIPE --> DB[("SQLAlchemy (SQLite / PostgreSQL)")]
    AUTH --> DB
    API -->|"Optional"| REDIS[("Redis Queue / Rate Limiter")]
```

---

## Tech Stack

- **Frontend:** Next.js 15 (App Router), React 19, TypeScript, Tailwind CSS v4, TanStack React Query, React Hook Form + Zod, Framer Motion, Lucide Icons, Sonner, Vitest
- **Backend:** FastAPI, Python 3.12, SQLAlchemy 2.0, Alembic, Pydantic v2, HTTPX, PyMuPDF, BeautifulSoup4, `youtube-transcript-api`, PyOTP, Argon2-CFFI, Pytest
- **Infrastructure:** SQLite (local dev) / PostgreSQL 16 (production), optional Redis 7, Docker & Docker Compose

---

## Security & Hardening

STUDYFORGE AI is built with defense-in-depth across authentication, ingestion, and API boundaries:

- **Password & Session Security:** Argon2id password hashing, `HttpOnly` `SameSite=Lax` session cookies, CSRF token (`sf_csrf` + `X-CSRF-Token`) enforcement on state-changing requests, and optional TOTP 2FA.
- **OAuth State Verification:** Constant-time `hmac.compare_digest` verification against `HttpOnly` `sf_oauth_state` cookies for Google, GitHub, and X OAuth flows.
- **SSRF Protection:** Strict public HTTP/HTTPS validation blocking `localhost`, `.local`, `.internal`, link-local metadata endpoints (`169.254.169.254`), and private/loopback resolved IPs before fetching webpages.
- **Upload Validation:** PDF magic-byte (`%PDF-`) verification and configurable max upload size limits (`MAX_UPLOAD_SIZE_MB`).
- **TLS Certificate Verification:** Enforces certificate verification via an OS + `certifi` trust store context (`app/core/http.py`) without disabling TLS validation.
- **Rate Limiting & Error Hygiene:** Endpoint-level rate limiting on auth, uploads, URL inspection, course generation, and tutor requests with structured error responses.

---

## Project Structure

```text
studyforge-ai/
├── backend/
│   ├── alembic/                  # Database migrations
│   ├── app/
│   │   ├── ai/                   # Pluggable AI providers, RAG indexing, Pydantic schemas
│   │   ├── core/                 # Config, DB, HTTP/TLS helper, logging, middleware, rate limit, security, SSRF
│   │   ├── ingestion/            # PDF (PyMuPDF), webpage (SSRF-guarded), YouTube transcript ingestion
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── modules/              # Feature routers & services (auth, courses, lessons, quizzes, tutor, planner, etc.)
│   │   └── workers/              # 13-stage resumable course generator pipeline
│   ├── tests/                    # Pytest security, ingestion, and workflow test suite
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── app/                  # Next.js App Router pages (public landing, auth, dashboard workspace)
│   │   ├── features/             # Marketing & interactive feature modules
│   │   └── shared/               # API client, providers, layout & UI components
│   └── package.json
├── .env.example                  # Safe environment template (no real secrets)
├── .gitignore                    # Excludes .env, *.db, .venv, node_modules, build artifacts
└── docker-compose.yml            # Multi-service production stack (Postgres, Redis, Backend, Frontend)
```

---

## Local Development Setup

### Prerequisites
- **Python 3.12+**
- **Node.js 20+** and **npm**

### 1. Backend (FastAPI + SQLite)

```bash
cd backend
cp ../.env.example .env
python -m venv .venv

# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
# macOS / Linux
# source .venv/bin/activate

pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

- API Base URL: `http://localhost:8000/api/v1`
- Interactive Swagger Docs: `http://localhost:8000/api/docs`

### 2. Frontend (Next.js 15 App Router)

```bash
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

- Web App URL: `http://localhost:3000`

---

## Environment Configuration (AI & OAuth)

Copy `.env.example` to `backend/.env` and configure only the providers you need. **Never commit real `.env` files.**

### AI Provider Options
- `AI_PROVIDER=mock` — Zero-config local development mode
- `AI_PROVIDER=gemini` — Set `GEMINI_API_KEY` and `GEMINI_MODEL=gemini-3.5-flash`
- `AI_PROVIDER=openai_compatible` — Set `AI_API_KEY`, `AI_BASE_URL`, and `AI_MODEL`
- `AI_PROVIDER=ollama` — Set `OLLAMA_BASE_URL` and `OLLAMA_MODEL`

### OAuth Callback URLs (Optional)
- **Google OAuth:** Authorized JS origin `http://localhost:3000` · Redirect URI `http://localhost:8000/api/v1/auth/oauth/google/callback`
- **GitHub OAuth:** Homepage URL `http://localhost:3000` · Callback URL `http://localhost:8000/api/v1/auth/oauth/github/callback`

---

## Docker Compose Deployment

```bash
cp .env.example .env
# Set a strong SECRET_KEY and provider keys in .env
docker compose up --build -d
```

> For HTTPS deployments in production, configure `COOKIE_SECURE=true`, update `FRONTEND_URL` / `BACKEND_URL` / `CORS_ORIGINS`, and supply a strong random `SECRET_KEY`.

---

## Automated Testing

### Backend (`pytest`)

```bash
cd backend
.\.venv\Scripts\pytest.exe -v   # or pytest -v
```

### Frontend (`vitest` & production build)

```bash
cd frontend
npm test
npm run build
```

---

## Documentation

- [Product Requirements](PRODUCT_REQUIREMENTS.md)
- [Technical Architecture](TECHNICAL_ARCHITECTURE.md)
- [Database Design](DATABASE_DESIGN.md)
- [UI Design System](UI_DESIGN_SYSTEM.md)
- [Development Roadmap](DEVELOPMENT_ROADMAP.md)
