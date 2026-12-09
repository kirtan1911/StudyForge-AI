# DATABASE_DESIGN.md — STUDYFORGE AI

## 1. Design Standards
- **Normalized Relational Schema** (3NF) managed with **SQLAlchemy 2.0** and **Alembic** migrations.
- **Compatibility**: Supports **PostgreSQL** in production and **SQLite** in zero-config local development using standard SQL types (`UUID` strings / `JSON` / `DateTime(timezone=True)`).
- **Conventions**:
  - Primary keys: UUID (`String(36)`) for clean external IDs without sequential enumeration leaks.
  - Timestamps: `created_at` and `updated_at` on all core tables.
  - Soft deletes: `deleted_at` on user-owned content (`courses`, `notes`, `roadmaps`, `study_plans`) so accidental deletion can be safely handled.
  - Indexes on foreign keys, `email`, `slug`, `status`, `due_at`, and lookup columns.

---

## 2. Entity Catalog (32 Normalized Tables)

### Identity & Auth
1. **`users`**: `id`, `email` (unique, indexed), `password_hash` (nullable for OAuth-only), `full_name`, `avatar_url`, `role` (`learner`/`admin`), `is_verified`, `totp_secret` (encrypted/nullable), `totp_enabled`, `preferred_daily_minutes` (default 60), `preferred_language`, `theme_preference` (`system`/`light`/`dark`), `deleted_at`, `created_at`, `updated_at`.
2. **`sessions`**: `id`, `user_id` (FK -> `users.id`), `token_hash` (unique, indexed), `csrf_token`, `user_agent`, `ip_address`, `expires_at`, `revoked_at`, `created_at`.
3. **`oauth_accounts`**: `id`, `user_id` (FK -> `users.id`), `provider` (`google`/`github`/`x`), `provider_account_id`, `email`, `created_at`, `updated_at`. Unique constraint `(provider, provider_account_id)`.
4. **`auth_tokens`** *(verification & password reset)*: `id`, `user_id` (FK), `token_hash`, `purpose` (`verify_email`/`reset_password`), `expires_at`, `used_at`, `created_at`.

### Courses & Content Structure
5. **`courses`**: `id`, `owner_id` (FK -> `users.id`), `title`, `slug` (unique, indexed), `description`, `difficulty` (`beginner`/`intermediate`/`advanced`), `language`, `learning_goal`, `preferred_style`, `category`, `thumbnail_url`, `estimated_total_minutes`, `visibility` (`private`/`public`), `status` (`draft`/`generating`/`ready`/`failed`), `deleted_at`, `created_at`, `updated_at`.
6. **`course_sources`**: `id`, `course_id` (FK -> `courses.id`), `source_type` (`youtube_video`/`youtube_playlist`/`pdf`/`text`/`webpage`), `source_url`, `external_id`, `title`, `author_or_channel`, `duration_seconds`, `raw_text`, `transcript_segments` (JSON list of `{start_sec, duration_sec, text}`), `metadata_json` (JSON), `created_at`, `updated_at`.
7. **`course_modules`**: `id`, `course_id` (FK -> `courses.id`), `order_index`, `title`, `description`, `estimated_minutes`, `created_at`, `updated_at`.
8. **`lessons`**: `id`, `course_id` (FK -> `courses.id`), `module_id` (FK -> `course_modules.id`), `order_index`, `title`, `summary`, `estimated_minutes`, `source_start_sec` (nullable), `source_end_sec` (nullable), `source_reference`, `created_at`, `updated_at`.
9. **`lesson_content`**: `id`, `lesson_id` (FK -> `lessons.id`, unique), `learning_objectives` (JSON array), `simple_explanation` (Text), `detailed_explanation` (Text), `examples` (JSON array), `key_takeaways` (JSON array), `related_lesson_ids` (JSON array), `created_at`, `updated_at`.
10. **`concepts`**: `id`, `course_id` (FK -> `courses.id`), `name`, `slug`, `definition`, `importance_level` (`core`/`supporting`), `created_at`, `updated_at`.
11. **`lesson_concepts`**: `id`, `lesson_id` (FK -> `lessons.id`), `concept_id` (FK -> `concepts.id`), `created_at`. Unique `(lesson_id, concept_id)`.

### Placement & Assessments
12. **`placement_tests`**: `id`, `course_id` (FK -> `courses.id`), `title`, `instructions`, `total_questions`, `created_at`, `updated_at`.
13. **`placement_questions`**: `id`, `placement_test_id` (FK -> `placement_tests.id`), `concept_id` (FK -> `concepts.id`, nullable), `order_index`, `question_text`, `options_json` (JSON), `correct_option_index`, `explanation`, `created_at`.
14. **`placement_attempts`**: `id`, `placement_test_id` (FK -> `placement_tests.id`), `user_id` (FK -> `users.id`), `score_percent`, `strong_concepts` (JSON), `weak_concepts` (JSON), `skipped_lesson_ids` (JSON), `recommended_lesson_ids` (JSON), `answers_json` (JSON), `completed_at`, `created_at`.
15. **`quizzes`**: `id`, `lesson_id` (FK -> `lessons.id`), `title`, `difficulty`, `time_limit_seconds` (nullable), `pass_percent` (default 70), `created_at`, `updated_at`.
16. **`quiz_questions`**: `id`, `quiz_id` (FK -> `quizzes.id`), `concept_id` (FK -> `concepts.id`, nullable), `order_index`, `question_type` (`mcq`/`true_false`/`short_answer`/`conceptual`), `prompt`, `options_json` (JSON, nullable), `correct_answer` (Text), `rubric` (Text, nullable), `explanation` (Text), `source_timestamp_sec` (nullable), `created_at`.
17. **`quiz_attempts`**: `id`, `quiz_id` (FK -> `quizzes.id`), `user_id` (FK -> `users.id`), `score_percent`, `correct_count`, `total_questions`, `weak_topics` (JSON), `duration_seconds`, `submitted_at`, `created_at`.
18. **`quiz_answers`**: `id`, `attempt_id` (FK -> `quiz_attempts.id`), `question_id` (FK -> `quiz_questions.id`), `user_answer` (Text), `is_correct` (Boolean), `score_ratio` (Float 0.0–1.0), `ai_feedback` (Text, nullable), `created_at`.

### Notes & Timestamps
19. **`notes`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`), `lesson_id` (FK -> `lessons.id`, nullable), `note_type` (`summary`/`detailed`/`definition`/`key_point`/`example`/`revision`/`personal`), `title`, `content` (Text), `is_ai_generated` (Boolean), `is_pinned` (Boolean), `tags_json` (JSON), `deleted_at`, `created_at`, `updated_at`.
20. **`timestamp_notes`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`), `lesson_id` (FK -> `lessons.id`), `timestamp_sec` (Integer, >= 0), `label`, `content` (Text), `is_pinned` (Boolean), `created_at`, `updated_at`.

### Study Planner, Progress & Spaced Repetition
21. **`study_plans`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`, nullable), `title`, `daily_minutes` (30/60/90/120), `learning_goal`, `target_deadline` (Date, nullable), `preferred_days_json` (JSON e.g. `["mon","tue",...]`), `estimated_completion_date` (Date, nullable), `is_active` (Boolean), `deleted_at`, `created_at`, `updated_at`.
22. **`study_tasks`**: `id`, `study_plan_id` (FK -> `study_plans.id`), `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`, nullable), `lesson_id` (FK -> `lessons.id`, nullable), `task_type` (`lesson`/`quiz`/`review`), `title`, `scheduled_date` (Date, indexed), `estimated_minutes`, `status` (`pending`/`completed`/`skipped`), `completed_at`, `created_at`, `updated_at`.
23. **`study_sessions`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`, nullable), `lesson_id` (FK -> `lessons.id`, nullable), `duration_seconds`, `activity_type` (`lesson`/`quiz`/`review`/`tutor`), `started_at`, `ended_at`, `created_at`.
24. **`learning_progress`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`), `lesson_id` (FK -> `lessons.id`), `status` (`not_started`/`in_progress`/`completed`/`skipped_by_placement`), `progress_percent`, `last_position_sec` (Integer, default 0), `completed_at`, `created_at`, `updated_at`. Unique `(user_id, lesson_id)`.
25. **`review_cards`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`), `concept_id` (FK -> `concepts.id`, nullable), `front_prompt` (Text), `back_answer` (Text), `ease_factor` (Float, default 2.5), `interval_days` (Integer, default 1), `repetitions` (Integer, default 0), `due_at` (DateTime, indexed), `last_reviewed_at`, `created_at`, `updated_at`.
26. **`review_history`**: `id`, `review_card_id` (FK -> `review_cards.id`), `user_id` (FK -> `users.id`), `quality_rating` (Integer 0–5), `previous_interval`, `new_interval`, `reviewed_at`.

### Roadmaps, RAG Tutor, Telemetry & Community
27. **`roadmaps`**: `id`, `user_id` (FK -> `users.id`), `title`, `slug`, `description`, `is_public` (Boolean), `is_curated` (Boolean), `estimated_hours`, `deleted_at`, `created_at`, `updated_at`.
28. **`roadmap_courses`**: `id`, `roadmap_id` (FK -> `roadmaps.id`), `course_id` (FK -> `courses.id`, nullable), `order_index`, `stage_title`, `objectives` (Text), `prerequisite_stage_id` (nullable), `estimated_hours`, `is_completed` (Boolean), `created_at`, `updated_at`.
29. **`tutor_conversations`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`), `lesson_id` (FK -> `lessons.id`, nullable), `title`, `created_at`, `updated_at`.
30. **`tutor_messages`**: `id`, `conversation_id` (FK -> `tutor_conversations.id`), `role` (`user`/`assistant`), `content` (Text), `citations_json` (JSON), `token_count` (Integer), `created_at`.
31. **`document_chunks`**: `id`, `course_id` (FK -> `courses.id`), `lesson_id` (FK -> `lessons.id`, nullable), `chunk_index`, `content` (Text), `source_label`, `timestamp_sec` (nullable), `embedding_json` (JSON list of floats), `created_at`.
32. **`ai_usage`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`, nullable), `provider`, `model`, `operation` (`course_gen`/`quiz_eval`/`tutor`/`embedding`), `prompt_tokens`, `completion_tokens`, `total_tokens`, `latency_ms`, `created_at`.
33. **`generation_jobs`**: `id`, `user_id` (FK -> `users.id`), `course_id` (FK -> `courses.id`, nullable), `idempotency_key` (unique, nullable), `status` (`queued`/`running`/`paused`/`completed`/`failed`/`canceled`), `current_step` (1–13), `current_step_label`, `progress_percent`, `config_json` (JSON), `checkpoint_data` (JSON), `error_message` (Text, nullable), `started_at`, `completed_at`, `created_at`, `updated_at`.
34. **`community_courses`**: `id`, `course_id` (FK -> `courses.id`, unique), `publisher_id` (FK -> `users.id`), `category`, `tags_json` (JSON), `learner_count` (Integer, default 0), `save_count` (Integer, default 0), `is_featured` (Boolean, default False), `published_at`, `updated_at`.
35. **`community_enrollments`** & **`community_reports`**: `community_enrollments` (`id`, `community_course_id`, `user_id`, `cloned_course_id`, `is_saved`, `created_at`) and `community_reports` (`id`, `community_course_id`, `reporter_id`, `reason`, `details`, `status`, `created_at`).
