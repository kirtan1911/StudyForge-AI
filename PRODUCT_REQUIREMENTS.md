# PRODUCT_REQUIREMENTS.md — STUDYFORGE AI

**Tagline:** *"Turn Any Learning Resource Into Your Personal AI Course."*

## 1. Product Vision & Objectives
STUDYFORGE AI is an original, production-oriented AI-powered personalized learning platform inspired by the distraction-free, structured educational UX of modern AI course builders. It enables learners to convert long educational YouTube videos, YouTube playlists, PDF documents, pasted educational text, and public web articles into structured, interactive courses with placement tests, study notes, timestamped annotations, quizzes, daily study plans, learning roadmaps, spaced-repetition reviews, and a course-aware RAG AI tutor.

### Core User Goals
- **Learn faster** by skipping concepts already mastered via placement tests.
- **Structure chaos** by turning 2–30 hour videos/playlists or dense PDFs into sequenced modules and bite-sized lessons.
- **Retain deeply** using structured notes, clickable source timestamps, lesson quizzes with moment-replay/explanation, and spaced-repetition flashcards.
- **Finish consistently** with personalized daily study plans (30 / 60 / 90 / 120 min/day) and multi-course roadmaps.
- **Track real progress** from database-backed activity metrics (zero fabricated stats; onboarding empty states for new users).

---

## 2. Target Audience & Personas
1. **Self-Taught Developer / Student:** Watches long YouTube tutorials/bootcamps and needs structure, notes, quizzes, and accountability to actually finish.
2. **University / Exam Learner:** Uploads lecture PDFs or playlists, creates timestamped/revision notes, and uses spaced repetition + quizzes before exams.
3. **Career Switcher:** Chains multiple courses into multi-stage Learning Roadmaps (e.g., Python → Data Structures → SQL → Statistics → Machine Learning → Deep Learning → Generative AI).

---

## 3. Functional Scope

### 3.1 Public Website
- **Landing Page (`/`)**: Hero with primary CTA ("Start Learning"), secondary CTA ("Paste a Link"), YouTube-to-course interactive workflow explanation, interactive feature showcases (Placement test reduction, Video/Article toggle, Quiz moment replay, URL paste preview, Daily pace selector, Roadmaps chain, Timestamped notes), sample course preview, illustrative learner stories (clearly labeled as illustrative), pricing overview link, FAQ link, and footer.
- **Features (`/features`)**: Deep dive into ingestion, AI course structuring, placement tests, notes, quizzes, planner, roadmaps, RAG tutor, and community sharing.
- **How It Works (`/how-it-works`)**: 3-step visual workflow (1. Paste a link/upload resource → 2. Take a 2-min placement test & set daily pace → 3. Learn, quiz, revise, and finish).
- **Pricing (`/pricing`)**: Transparent tiers (Free/Starter, Pro, Max) with monthly/yearly toggle and FAQ.
- **FAQ (`/faq`)**: Comprehensive answers on course building, source limits, privacy, placement tests, and AI usage.
- **Auth Pages (`/login`, `/register`, `/forgot-password`, `/reset-password`, `/verify-email`)**: Email/password registration & login, Google OAuth, GitHub OAuth, optional X OAuth (when configured), and password reset.
- **Legal Pages (`/terms`, `/privacy`)**: Clear Terms & Conditions and Privacy Policy.

### 3.2 Authenticated Application Shell (`/dashboard/*`)
All `/dashboard/*` routes enforce server-side session authentication and redirect unauthenticated users to `/login?callbackUrl=...`.
- **Consistent Shell**: Collapsible sidebar navigation, top header with search/command quick link, notifications popover, light/dark theme toggle, user profile menu, and responsive mobile drawer navigation.
- **Pages**:
  1. `/dashboard`: Personalized overview (greeting, today's date, motivational message, continue learning CTA, DB-backed stats, today's learning plan, upcoming reviews, recent activity, and welcoming onboarding empty state for new accounts).
  2. `/dashboard/courses`: Enrolled & created courses library with search, status/difficulty filters, progress bars, and course detail view (`/dashboard/courses/[courseId]`) with syllabus, placement test launcher, and lesson player (`/dashboard/courses/[courseId]/lessons/[lessonId]`).
  3. `/dashboard/create`: Multi-source Course Builder supporting YouTube Video URL, YouTube Playlist URL, PDF Upload, Educational Text, and Public Webpage URL with source validation, metadata/transcript preview, course configuration, and real-time background job progress (pause/retry/cancel/resume).
  4. `/dashboard/roadmaps`: Curated & custom multi-course learning roadmaps with prerequisites, estimated durations, completion status, and next recommended course.
  5. `/dashboard/planner`: Personalized daily/weekly study scheduler supporting 30/60/90/120 min daily durations, deadlines, preferred study days, manual rescheduling, and confirmation before overwriting an existing plan.
  6. `/dashboard/notes`: Centralized searchable workspace for AI-generated notes (summary, detailed, definitions, key points, examples, revision) and timestamped notes with pin, edit, debounced autosave, export (Markdown/JSON), and delete.
  7. `/dashboard/reviews`: Spaced-repetition review queue (SM-2 style scheduling) with due concept flashcards, rating controls, and review history.
  8. `/dashboard/analytics`: Database-backed learning analytics (weekly study minutes, quiz accuracy trends, weak topics, course completion breakdown, AI token usage summary).
  9. `/dashboard/community`: Browse, search, filter by category, preview, join, save, or report publicly shared courses; publish/unpublish own courses.
  10. `/dashboard/settings`: Profile management, password change, connected OAuth accounts, optional 2FA (TOTP) setup, learning preferences, active sessions, and account deletion.

---

## 4. Core Feature Requirements

### 4.1 YouTube & Multi-Source Course Generator
- Accepts: YouTube Video URL, YouTube Playlist URL, PDF file (max 20 MB, magic-byte validated), raw educational text, and public webpage URL (SSRF-protected).
- **Pre-generation Preview**: Validates URL/file, extracts metadata & accessible transcript/text without bypassing private access or paywalls, displays duration/source info, and lets user configure title, description, difficulty (`beginner`/`intermediate`/`advanced`), language, learning goal, daily study duration, learning style, target lesson count, and quiz difficulty.
- **13-Stage Pipeline with Persistence & Recovery**:
  1. Validate source → 2. Retrieve source info → 3. Extract transcript/text → 4. Clean & normalize → 5. Segment content → 6. Generate outline → 7. Generate modules → 8. Generate lessons → 9. Generate concepts → 10. Generate study notes → 11. Generate quizzes → 12. Validate structured output → 13. Persist records & chunk embeddings.
- Tracks stage checkpoints in `generation_jobs` so failed/paused jobs can be retried, resumed from the last completed stage, or canceled cleanly.

### 4.2 Intelligent Learning Engine & Placement Test
- **Placement Test**: Topic-based diagnostic questions generated from the course outline; evaluates answers, identifies strong vs. weak concepts, marks mastered lessons as `skipped_by_placement`, and calculates reduced study time.
- **Lesson Viewer**: Distraction-free Video/Source + Article mode toggle; displays estimated duration, learning objectives, simple & detailed explanations, important concepts, examples, key takeaways, source reference, related lessons, inline notes + timestamped notes, AI Tutor drawer, and lesson completion toggle.

### 4.3 Notes, Quizzes, Planner, Roadmaps, RAG Tutor & Community
- **Notes**: Structured AI note types + user notes + real transcript timestamp notes (`never fabricated`). Debounced autosave with optimistic status & retry on failure.
- **Quizzes**: MCQ, True/False, Short Answer, and Conceptual questions. Correct answers are never sent to the client before submission. Deterministic grading for objective items; rubric-based AI evaluation for subjective answers. Wrong answers link to source timestamp/section where available.
- **Daily Study Planner**: Generates day-by-day tasks based on available daily minutes (30/60/90/120), deadline, preferred study days, pending lessons, and due reviews. Requires explicit confirmation before overwriting existing plans.
- **AI Learning Assistant (RAG)**: Course-aware chat assistant backed by chunked lesson/source embeddings (`document_chunks`), vector similarity retrieval, strict grounded citations (`never invent citations`), and pluggable AI providers (OpenAI-compatible cloud, Gemini, local Ollama, and labeled Development Mock provider).

---

## 5. Non-Functional Requirements
- **Security**: Argon2id password hashing, HttpOnly/SameSite cookies, CSRF double-submit/origin checks, strict Pydantic & Zod validation, SSRF IP blocklist for URLs, PDF magic-byte/MIME validation, rate limiting on auth & AI endpoints, server-side ownership checks on every resource.
- **Reliability**: Idempotency keys on generation/submission endpoints, database transactions, timeouts & bounded exponential retries on AI calls, structured JSON logging with request IDs, health & readiness endpoints.
- **Accessibility & UX**: Semantic HTML, keyboard navigation, focus rings, ARIA labels, skeleton loaders, toast notifications (`sonner`), responsive mobile/tablet/desktop layouts, light & dark modes.
