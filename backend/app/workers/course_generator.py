import asyncio
import json
import logging
import re
import secrets
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.ai.providers import AIService, _extract_json_block
from app.ai.rag import index_course_chunks
from app.ai.schemas import GeneratedCoursePlan
from app.core.database import SessionLocal
from app.core.exceptions import ValidationAppError
from app.core.security import utc_now
from app.ingestion.youtube import inspect_youtube_source
from app.ingestion.webpage import extract_webpage_text
from app.models.assessment import (
    PlacementQuestion,
    PlacementTest,
    Quiz,
    QuizQuestion,
)
from app.models.course import (
    Concept,
    Course,
    CourseModule,
    CourseSource,
    GenerationJob,
    Lesson,
    LessonConcept,
    LessonContent,
)
from app.models.learning import Note, ReviewCard

logger = logging.getLogger("studyforge.generator")

STEP_LABELS = {
    1: "Validating source",
    2: "Retrieving source metadata",
    3: "Extracting transcript or document text",
    4: "Cleaning and normalizing content",
    5: "Dividing content into sections",
    6: "Generating course outline",
    7: "Structuring modules",
    8: "Writing lessons",
    9: "Extracting key concepts",
    10: "Generating study notes",
    11: "Creating lesson quizzes & placement test",
    12: "Validating structured output",
    13: "Saving course and indexing AI tutor",
}


def _slugify(text: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "course"
    return f"{base}-{secrets.token_hex(3)}"


def _update_job(
    db: Session,
    job: GenerationJob,
    *,
    step: Optional[int] = None,
    status: Optional[str] = None,
    checkpoint: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None,
) -> None:
    if step is not None:
        job.current_step = step
        job.current_step_label = STEP_LABELS.get(step, "Processing")
        job.progress_percent = min(100, int((step / 13) * 100))
    if status is not None:
        job.status = status
    if checkpoint is not None:
        job.checkpoint_data = checkpoint
    if error_message is not None:
        job.error_message = error_message
    db.commit()


def _should_halt(db: Session, job_id: str) -> Optional[str]:
    db.expire_all()
    fresh = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
    if not fresh:
        return "canceled"
    if fresh.status in {"paused", "canceled"}:
        return fresh.status
    return None


def _build_sections(
    normalized_text: str,
    segments: List[Dict[str, Any]],
    num_lessons: int,
) -> List[Dict[str, Any]]:
    if segments:
        chunk_size = max(1, len(segments) // max(1, num_lessons))
        sections = []
        for idx in range(num_lessons):
            start_i = idx * chunk_size
            end_i = len(segments) if idx == num_lessons - 1 else (idx + 1) * chunk_size
            slice_segs = segments[start_i:end_i]
            if not slice_segs:
                continue
            text = " ".join(s["text"] for s in slice_segs)
            sections.append(
                {
                    "index": len(sections) + 1,
                    "text": text[:3000],
                    "start_sec": int(slice_segs[0]["start_sec"]),
                    "end_sec": int(slice_segs[-1]["start_sec"]) + int(slice_segs[-1]["duration_sec"]),
                }
            )
        if sections:
            return sections

    words = normalized_text.split()
    if not words:
        return [
            {
                "index": i + 1,
                "text": f"Core topic module section {i + 1}",
                "start_sec": None,
                "end_sec": None,
            }
            for i in range(num_lessons)
        ]

    if len(words) < num_lessons * 12:
        topic_angles = [
            "Core Concepts & Mental Models",
            "Architecture & Key Mechanics",
            "Practical Examples & Workflows",
            "Common Pitfalls & Best Practices",
            "Applied Mastery & Synthesis",
        ]
        base_text = normalized_text or "Structured educational overview."
        return [
            {
                "index": i + 1,
                "text": f"{base_text} Focus area {i + 1}: {topic_angles[i % len(topic_angles)]}.",
                "start_sec": None,
                "end_sec": None,
            }
            for i in range(num_lessons)
        ]

    step = max(12, len(words) // max(1, num_lessons))
    sections = []
    for i in range(num_lessons):
        w_slice = words[i * step : (len(words) if i == num_lessons - 1 else (i + 1) * step)]
        if not w_slice:
            break
        sections.append(
            {
                "index": i + 1,
                "text": " ".join(w_slice)[:3000],
                "start_sec": None,
                "end_sec": None,
            }
        )
    return sections or [{"index": 1, "text": normalized_text[:3000], "start_sec": None, "end_sec": None}]


def _extract_key_terms(text: str, fallback_title: str) -> List[str]:
    candidates = re.findall(r"\b[A-Z][a-zA-Z0-9]{2,}(?:\s+[A-Z][a-zA-Z0-9]{2,})?\b", text)
    seen = []
    stop = {"The", "This", "That", "With", "From", "Into", "Your", "Course", "Lesson"}
    for c in candidates:
        if c not in stop and c not in seen:
            seen.append(c)
        if len(seen) >= 4:
            break
    if not seen:
        words = [w.strip(".,:;!?") for w in fallback_title.split() if len(w) > 3]
        seen = [w.capitalize() for w in words[:3]] or ["Core Concept", "Applied Pattern"]
    return seen


def _format_source_type(source_type: str) -> str:
    return {
        "youtube_video": "YouTube video",
        "youtube_playlist": "YouTube playlist",
        "pdf": "PDF document",
        "webpage": "Web article",
        "text": "study notes",
    }.get(source_type, "learning resource")


def _synthesize_mock_course(
    config: Dict[str, Any],
    source_meta: Dict[str, Any],
    sections: List[Dict[str, Any]],
) -> GeneratedCoursePlan:
    title = (config.get("title") or source_meta.get("title") or "Personalized AI Course").strip()
    source_label = _format_source_type(str(source_meta.get("source_type", "text")))
    description = (
        config.get("description")
        or f"Structured {config.get('difficulty', 'beginner')} course generated from {source_label}."
    ).strip()
    difficulty = config.get("difficulty", "beginner")
    goal = config.get("learning_goal") or "Master the core concepts and apply them with confidence"
    quiz_diff = config.get("quiz_difficulty", difficulty)
    per_lesson_mins = max(8, min(30, int(config.get("daily_study_minutes", 60)) // 3))

    num_modules = 2 if len(sections) >= 4 else 1
    mid = (len(sections) + 1) // num_modules

    modules_data = []
    for m_idx in range(num_modules):
        sec_slice = sections[m_idx * mid : (len(sections) if m_idx == num_modules - 1 else (m_idx + 1) * mid)]
        if not sec_slice:
            continue
        lessons_data = []
        for s_idx, sec in enumerate(sec_slice):
            raw_excerpt = sec["text"].strip()
            sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", raw_excerpt) if len(s.strip()) > 15]
            lead = sentences[0] if sentences else f"Foundational principles of {title} (part {sec['index']})."
            body_detail = " ".join(sentences[:5]) if sentences else (
                f"This lesson breaks down {title} section {sec['index']} aligned with your goal: {goal}."
            )
            terms = _extract_key_terms(raw_excerpt, title)
            primary_term = terms[0]
            secondary_term = terms[1] if len(terms) > 1 else f"{primary_term} Workflow"

            lesson_title = (
                f"{primary_term}: Core Foundations"
                if sec["index"] == 1
                else f"Applying {primary_term} & {secondary_term}"
            )
            if len(sec_slice) > 1:
                lesson_title = f"Part {sec['index']}: {primary_term}"

            start_sec = sec.get("start_sec")
            end_sec = sec.get("end_sec")
            source_ref = source_meta.get("source_url") or source_meta.get("title")

            concepts = [
                {
                    "name": t,
                    "definition": f"{t} is a key concept covered in {lesson_title} supporting {goal}.",
                    "importance_level": "core" if i == 0 else "supporting",
                }
                for i, t in enumerate(terms[:3])
            ]

            notes = [
                {
                    "note_type": "summary",
                    "title": f"{lesson_title} — Summary",
                    "content": lead,
                },
                {
                    "note_type": "key_point",
                    "title": f"{lesson_title} — Key Points",
                    "content": f"- Focus on {primary_term}\n- Connect {secondary_term} to {goal}\n- Review examples before attempting the quiz",
                },
                {
                    "note_type": "revision",
                    "title": f"{lesson_title} — Quick Revision",
                    "content": f"Remember: {primary_term} underpins this section. Revisit {source_ref} if any step feels unclear.",
                },
            ]

            quiz_questions = [
                {
                    "question_type": "mcq",
                    "prompt": f"Which concept is the central focus of '{lesson_title}'?",
                    "options": [
                        primary_term,
                        "Unrelated legacy configuration",
                        "Manual boilerplate duplication",
                        "Skipping conceptual verification",
                    ],
                    "correct_answer": primary_term,
                    "explanation": f"'{lesson_title}' centers on {primary_term} and how it supports {goal}.",
                    "source_timestamp_sec": start_sec,
                    "concept_name": primary_term,
                },
                {
                    "question_type": "true_false",
                    "prompt": f"True or False: Understanding {primary_term} helps achieve the goal '{goal}'.",
                    "options": ["True", "False"],
                    "correct_answer": "True",
                    "explanation": f"{primary_term} directly builds toward the stated learning goal.",
                    "source_timestamp_sec": start_sec,
                    "concept_name": primary_term,
                },
                {
                    "question_type": "short_answer",
                    "prompt": f"In 1-2 sentences, explain the role of {primary_term} covered in this lesson ({quiz_diff} level).",
                    "options": None,
                    "correct_answer": f"{primary_term} enables structured understanding and practical application in {title}.",
                    "rubric": f"Mentions {primary_term}, {secondary_term}, or its practical benefit in {title}.",
                    "explanation": f"A strong response explains what {primary_term} does and why it matters in {title}.",
                    "source_timestamp_sec": start_sec,
                    "concept_name": primary_term,
                },
            ]

            lessons_data.append(
                {
                    "title": lesson_title[:200],
                    "summary": lead[:300],
                    "estimated_minutes": per_lesson_mins,
                    "source_start_sec": start_sec,
                    "source_end_sec": end_sec,
                    "source_reference": source_ref,
                    "learning_objectives": [
                        f"Understand the core idea behind {primary_term}",
                        f"Connect {secondary_term} to real-world workflows",
                        f"Verify mastery via the end-of-lesson {quiz_diff} quiz",
                    ],
                    "simple_explanation": f"At its simplest, {lesson_title} teaches you how {primary_term} works without unnecessary jargon. {lead}",
                    "detailed_explanation": f"{body_detail}\n\nIn the context of {title} ({difficulty} level), mastering {primary_term} and {secondary_term} bridges theory with hands-on execution.",
                    "examples": [
                        f"Example: Applying {primary_term} step-by-step inside a small {title} exercise.",
                        f"Check: Contrast {primary_term} with {secondary_term} when debugging or reviewing.",
                    ],
                    "key_takeaways": [
                        f"{primary_term} is essential for progressing through {title}.",
                        f"Break complex topics into small testable steps.",
                    ],
                    "concepts": concepts,
                    "notes": notes,
                    "quiz_questions": quiz_questions,
                }
            )

        modules_data.append(
            {
                "title": "Module 1: Core Foundations" if m_idx == 0 else "Module 2: Applied Mastery",
                "description": (
                    f"Core building blocks of {title}."
                    if m_idx == 0
                    else f"Practical synthesis and deeper mastery of {title}."
                ),
                "lessons": lessons_data,
            }
        )

    return GeneratedCoursePlan(
        title=title[:200],
        description=description,
        category=config.get("category") or "Programming & AI",
        modules=modules_data,
    )


_IMPORTANCE_MAP = {
    "core": "core",
    "high": "core",
    "primary": "core",
    "essential": "core",
    "key": "core",
    "critical": "core",
    "supporting": "supporting",
    "secondary": "supporting",
    "medium": "supporting",
    "low": "supporting",
    "minor": "supporting",
    "optional": "supporting",
}

_NOTE_TYPE_MAP = {
    "summary": "summary",
    "overview": "summary",
    "recap": "summary",
    "detailed": "detailed",
    "detail": "detailed",
    "deep_dive": "detailed",
    "explanation": "detailed",
    "definition": "definition",
    "term": "definition",
    "glossary": "definition",
    "key_point": "key_point",
    "keypoint": "key_point",
    "key point": "key_point",
    "tip": "key_point",
    "takeaway": "key_point",
    "highlight": "key_point",
    "insight": "key_point",
    "example": "example",
    "case_study": "example",
    "revision": "revision",
    "review": "revision",
    "flashcard": "revision",
}

_QUESTION_TYPE_MAP = {
    "mcq": "mcq",
    "multiple_choice": "mcq",
    "multiple-choice": "mcq",
    "multiple choice": "mcq",
    "choice": "mcq",
    "true_false": "true_false",
    "true/false": "true_false",
    "true-false": "true_false",
    "boolean": "true_false",
    "tf": "true_false",
    "short_answer": "short_answer",
    "short-answer": "short_answer",
    "short answer": "short_answer",
    "short": "short_answer",
    "open": "short_answer",
    "open_ended": "short_answer",
    "conceptual": "conceptual",
    "concept": "conceptual",
    "essay": "conceptual",
}


def _as_str_list(value: Any, fallback: List[str]) -> List[str]:
    if isinstance(value, list):
        items = [str(v).strip() for v in value if str(v).strip()]
        if items:
            return items
    elif isinstance(value, str) and value.strip():
        return [value.strip()]
    return fallback


def _as_int_or_none(value: Any) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _normalize_ai_course_plan(
    parsed: Any,
    config: Dict[str, Any],
    source_meta: Dict[str, Any],
) -> Dict[str, Any]:
    """Normalize minor LLM JSON schema variations before strict Pydantic validation."""
    if not isinstance(parsed, dict):
        return {}

    raw_modules = parsed.get("modules") if isinstance(parsed.get("modules"), list) else []
    normalized_modules: List[Dict[str, Any]] = []

    for m_idx, mod in enumerate(raw_modules):
        if not isinstance(mod, dict):
            continue
        raw_lessons = mod.get("lessons") if isinstance(mod.get("lessons"), list) else []
        normalized_lessons: List[Dict[str, Any]] = []

        for l_idx, lesson in enumerate(raw_lessons):
            if not isinstance(lesson, dict):
                continue
            l_title = str(lesson.get("title") or f"Lesson {l_idx + 1}").strip()[:200]
            summary = str(lesson.get("summary") or l_title).strip()
            simple = str(lesson.get("simple_explanation") or summary).strip()
            detailed = str(lesson.get("detailed_explanation") or simple).strip()

            est_raw = _as_int_or_none(lesson.get("estimated_minutes"))
            est_minutes = max(3, min(120, est_raw if est_raw is not None else 15))

            concepts = []
            for c in lesson.get("concepts") if isinstance(lesson.get("concepts"), list) else []:
                if not isinstance(c, dict) or not c.get("name"):
                    continue
                imp_key = str(c.get("importance_level") or "core").strip().lower()
                concepts.append(
                    {
                        "name": str(c["name"]).strip()[:120],
                        "definition": str(c.get("definition") or c["name"]).strip(),
                        "importance_level": _IMPORTANCE_MAP.get(imp_key, "core"),
                    }
                )

            notes = []
            for n in lesson.get("notes") if isinstance(lesson.get("notes"), list) else []:
                if not isinstance(n, dict):
                    continue
                n_type_key = str(n.get("note_type") or "key_point").strip().lower()
                n_title = str(n.get("title") or "Key Takeaway").strip()[:160]
                n_content = str(n.get("content") or summary).strip()
                notes.append(
                    {
                        "note_type": _NOTE_TYPE_MAP.get(n_type_key, "key_point"),
                        "title": n_title,
                        "content": n_content,
                    }
                )

            quiz_questions = []
            for q in lesson.get("quiz_questions") if isinstance(lesson.get("quiz_questions"), list) else []:
                if not isinstance(q, dict) or not q.get("prompt"):
                    continue
                opts = q.get("options")
                norm_opts: Optional[List[str]] = None
                if isinstance(opts, list) and opts:
                    norm_opts = [
                        str(o.get("text") if isinstance(o, dict) else o).strip()
                        for o in opts
                        if str(o.get("text") if isinstance(o, dict) else o).strip()
                    ] or None
                q_key = str(q.get("question_type") or "").strip().lower()
                q_type = _QUESTION_TYPE_MAP.get(q_key, "mcq" if norm_opts else "short_answer")
                if q_type == "true_false" and not norm_opts:
                    norm_opts = ["True", "False"]
                correct_ans = str(q.get("correct_answer") or (norm_opts[0] if norm_opts else "")).strip()
                quiz_questions.append(
                    {
                        "question_type": q_type,
                        "prompt": str(q["prompt"]).strip(),
                        "options": norm_opts,
                        "correct_answer": correct_ans,
                        "rubric": str(q["rubric"]).strip() if q.get("rubric") else None,
                        "explanation": str(q.get("explanation") or summary).strip(),
                        "source_timestamp_sec": _as_int_or_none(q.get("source_timestamp_sec")),
                        "concept_name": str(q["concept_name"]).strip() if q.get("concept_name") else None,
                    }
                )

            normalized_lessons.append(
                {
                    "title": l_title,
                    "summary": summary,
                    "estimated_minutes": est_minutes,
                    "source_start_sec": _as_int_or_none(lesson.get("source_start_sec")),
                    "source_end_sec": _as_int_or_none(lesson.get("source_end_sec")),
                    "source_reference": str(lesson["source_reference"]).strip()
                    if lesson.get("source_reference")
                    else None,
                    "learning_objectives": _as_str_list(
                        lesson.get("learning_objectives"), [f"Understand {l_title}"]
                    ),
                    "simple_explanation": simple,
                    "detailed_explanation": detailed,
                    "examples": _as_str_list(lesson.get("examples"), [summary]),
                    "key_takeaways": _as_str_list(lesson.get("key_takeaways"), [summary]),
                    "concepts": concepts,
                    "notes": notes,
                    "quiz_questions": quiz_questions,
                }
            )

        if not normalized_lessons:
            continue
        m_title = str(mod.get("title") or f"Module {m_idx + 1}").strip()[:200]
        m_desc = str(mod.get("description") or mod.get("summary") or f"Lessons covering {m_title}").strip()
        normalized_modules.append(
            {
                "title": m_title,
                "description": m_desc,
                "lessons": normalized_lessons,
            }
        )

    fallback_title = str(config.get("title") or source_meta.get("title") or "Generated Course").strip()[:200]
    return {
        "title": str(parsed.get("title") or fallback_title).strip()[:200],
        "description": str(parsed.get("description") or config.get("description") or fallback_title).strip(),
        "category": str(parsed.get("category") or config.get("category") or "General").strip()[:64],
        "modules": normalized_modules,
    }


async def _generate_with_ai_or_mock(
    ai: AIService,
    db: Session,
    user_id: str,
    config: Dict[str, Any],
    source_meta: Dict[str, Any],
    sections: List[Dict[str, Any]],
) -> GeneratedCoursePlan:
    if ai.active_provider != "mock":
        sys_prompt = (
            "You are an expert curriculum architect. Given source content sections, produce ONLY valid JSON "
            "matching this exact schema:\n"
            '{"title": str, "description": str, "category": str, "modules": [{"title": str, "description": str, '
            '"lessons": [{"title": str, "summary": str, "estimated_minutes": int (3..120), '
            '"source_start_sec": int|null, "source_end_sec": int|null, "source_reference": str|null, '
            '"learning_objectives": [str], "simple_explanation": str, "detailed_explanation": str, '
            '"examples": [str], "key_takeaways": [str], '
            '"concepts": [{"name": str, "definition": str, "importance_level": "core"|"supporting"}], '
            '"notes": [{"note_type": "summary"|"detailed"|"definition"|"key_point"|"example"|"revision", '
            '"title": str, "content": str}], '
            '"quiz_questions": [{"question_type": "mcq"|"true_false"|"short_answer"|"conceptual", '
            '"prompt": str, "options": [str]|null, "correct_answer": str, "rubric": str|null, '
            '"explanation": str, "source_timestamp_sec": int|null, "concept_name": str|null}]}]}]}.\n'
            "Every module MUST include description and at least 1 complete lesson. "
            "Never invent source_start_sec, source_end_sec, or source_timestamp_sec if the section start_sec is null."
        )
        usr_prompt = json.dumps(
            {
                "title": config.get("title") or source_meta.get("title"),
                "difficulty": config.get("difficulty", "beginner"),
                "language": config.get("language", "English"),
                "learning_goal": config.get("learning_goal", ""),
                "preferred_style": config.get("preferred_style", "balanced"),
                "quiz_difficulty": config.get("quiz_difficulty", "intermediate"),
                "sections": sections,
            },
            ensure_ascii=False,
        )
        raw, _ = await ai.complete_text(
            sys_prompt,
            usr_prompt,
            operation="course_gen",
            db=db,
            user_id=user_id,
            json_mode=True,
        )
        parsed = _extract_json_block(raw)
        normalized = _normalize_ai_course_plan(parsed, config, source_meta)
        return GeneratedCoursePlan.model_validate(normalized)

    plan = _synthesize_mock_course(config, source_meta, sections)
    ai.log_mock_usage(
        db,
        user_id,
        None,
        "course_gen",
        " ".join(s["text"][:200] for s in sections),
        plan.model_dump_json()[:1500],
    )
    return plan


async def run_generation_job(job_id: str) -> None:
    db = SessionLocal()
    ai = AIService()
    try:
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if not job or job.status in {"completed", "canceled"}:
            return

        job.status = "running"
        job.started_at = job.started_at or utc_now()
        job.error_message = None
        db.commit()

        cp = dict(job.checkpoint_data or {})
        cfg = dict(job.config_json or {})
        source_type = cfg.get("source_type", "text")

        # Step 1 & 2 & 3: Validate, Retrieve Metadata, Extract Text
        if job.current_step < 3:
            _update_job(db, job, step=1)
            if _should_halt(db, job_id):
                return

            if source_type in {"youtube_video", "youtube_playlist"}:
                yt = await inspect_youtube_source(cfg["source_url"])
                _update_job(db, job, step=2)
                supplemental = (cfg.get("raw_text") or "").strip()
                combined_text = yt.raw_text or supplemental or (
                    f"Course topic: {cfg.get('title') or yt.title}. "
                    f"Creator: {yt.author_or_channel}. "
                    f"Learning goal: {cfg.get('learning_goal') or 'Structured mastery'}."
                )
                cp["source_meta"] = {
                    "source_type": yt.source_type,
                    "source_url": yt.canonical_url,
                    "external_id": yt.video_id or yt.playlist_id,
                    "title": cfg.get("title") or yt.title,
                    "author_or_channel": yt.author_or_channel,
                    "thumbnail_url": yt.thumbnail_url,
                    "duration_seconds": yt.duration_seconds,
                    "transcript_available": yt.transcript_available,
                    "transcript_segments": yt.transcript_segments,
                    "raw_text": combined_text,
                }
            elif source_type == "webpage":
                _update_job(db, job, step=2)
                page = await extract_webpage_text(cfg["source_url"])
                cp["source_meta"] = {
                    "source_type": "webpage",
                    "source_url": page["canonical_url"],
                    "external_id": None,
                    "title": cfg.get("title") or page["title"],
                    "author_or_channel": "Web Article",
                    "thumbnail_url": None,
                    "duration_seconds": None,
                    "transcript_available": False,
                    "transcript_segments": [],
                    "raw_text": page["raw_text"],
                }
            else:
                _update_job(db, job, step=2)
                raw_text = (cfg.get("raw_text") or "").strip()
                if len(raw_text) < 40:
                    raise ValidationAppError("Source text is too short to generate a structured course.")
                cp["source_meta"] = {
                    "source_type": source_type,
                    "source_url": cfg.get("source_url"),
                    "external_id": None,
                    "title": cfg.get("title") or "Custom Study Course",
                    "author_or_channel": cfg.get("author_or_channel") or "Uploaded Resource",
                    "thumbnail_url": None,
                    "duration_seconds": None,
                    "transcript_available": False,
                    "transcript_segments": [],
                    "raw_text": raw_text,
                }
            _update_job(db, job, step=3, checkpoint=cp)

        if _should_halt(db, job_id):
            return

        # Step 4: Clean & Normalize
        if job.current_step < 4:
            raw = cp["source_meta"]["raw_text"]
            cp["normalized_text"] = " ".join(raw.split())
            _update_job(db, job, step=4, checkpoint=cp)

        if _should_halt(db, job_id):
            return

        # Step 5: Segment Content
        if job.current_step < 5:
            target_lessons = max(2, min(12, int(cfg.get("num_lessons", 4))))
            cp["sections"] = _build_sections(
                cp["normalized_text"],
                cp["source_meta"].get("transcript_segments", []),
                target_lessons,
            )
            _update_job(db, job, step=5, checkpoint=cp)

        if _should_halt(db, job_id):
            return

        # Steps 6-12: Outline, Modules, Lessons, Concepts, Notes, Quizzes, Validation
        if job.current_step < 12:
            _update_job(db, job, step=6)
            plan = await _generate_with_ai_or_mock(
                ai, db, job.user_id, cfg, cp["source_meta"], cp["sections"]
            )
            for s in range(7, 13):
                if _should_halt(db, job_id):
                    cp["generated_plan"] = plan.model_dump()
                    _update_job(db, job, step=s - 1, checkpoint=cp)
                    return
                _update_job(db, job, step=s)
            cp["generated_plan"] = plan.model_dump()
            _update_job(db, job, step=12, checkpoint=cp)

        if _should_halt(db, job_id):
            return

        # Step 13: Atomic Database Persistence
        plan = GeneratedCoursePlan.model_validate(cp["generated_plan"])
        src_meta = cp["source_meta"]

        if job.course_id:
            existing_course = db.query(Course).filter(Course.id == job.course_id).first()
            if existing_course:
                _update_job(db, job, step=13, status="completed")
                return

        total_minutes = sum(
            lesson.estimated_minutes for mod in plan.modules for lesson in mod.lessons
        )
        course = Course(
            owner_id=job.user_id,
            title=plan.title,
            slug=_slugify(plan.title),
            description=plan.description,
            difficulty=cfg.get("difficulty", "beginner"),
            language=cfg.get("language", "English"),
            learning_goal=cfg.get("learning_goal", ""),
            preferred_style=cfg.get("preferred_style", "balanced"),
            category=plan.category or cfg.get("category") or "General",
            thumbnail_url=src_meta.get("thumbnail_url"),
            estimated_total_minutes=total_minutes,
            visibility="private",
            status="ready",
        )
        db.add(course)
        db.flush()

        db.add(
            CourseSource(
                course_id=course.id,
                source_type=src_meta["source_type"],
                source_url=src_meta.get("source_url"),
                external_id=src_meta.get("external_id"),
                title=src_meta["title"],
                author_or_channel=src_meta.get("author_or_channel"),
                duration_seconds=src_meta.get("duration_seconds"),
                raw_text=src_meta["raw_text"][:200_000],
                transcript_segments=src_meta.get("transcript_segments", [])[:2000],
                metadata_json={"transcript_available": src_meta.get("transcript_available", False)},
            )
        )

        concept_map: Dict[str, Concept] = {}
        global_lesson_idx = 0
        all_created_lessons: List[Lesson] = []

        for m_idx, mod_data in enumerate(plan.modules, start=1):
            mod = CourseModule(
                course_id=course.id,
                order_index=m_idx,
                title=mod_data.title,
                description=mod_data.description,
                estimated_minutes=sum(l.estimated_minutes for l in mod_data.lessons),
            )
            db.add(mod)
            db.flush()

            for l_data in mod_data.lessons:
                global_lesson_idx += 1
                lesson = Lesson(
                    course_id=course.id,
                    module_id=mod.id,
                    order_index=global_lesson_idx,
                    title=l_data.title,
                    summary=l_data.summary,
                    estimated_minutes=l_data.estimated_minutes,
                    source_start_sec=l_data.source_start_sec,
                    source_end_sec=l_data.source_end_sec,
                    source_reference=l_data.source_reference or src_meta.get("source_url"),
                )
                db.add(lesson)
                db.flush()
                all_created_lessons.append(lesson)

                db.add(
                    LessonContent(
                        lesson_id=lesson.id,
                        learning_objectives=l_data.learning_objectives,
                        simple_explanation=l_data.simple_explanation,
                        detailed_explanation=l_data.detailed_explanation,
                        examples=l_data.examples,
                        key_takeaways=l_data.key_takeaways,
                        related_lesson_ids=[],
                    )
                )

                for c_data in l_data.concepts:
                    c_slug = re.sub(r"[^a-z0-9]+", "-", c_data.name.lower()).strip("-") or "concept"
                    if c_slug not in concept_map:
                        c_obj = Concept(
                            course_id=course.id,
                            name=c_data.name,
                            slug=c_slug,
                            definition=c_data.definition,
                            importance_level=c_data.importance_level,
                        )
                        db.add(c_obj)
                        db.flush()
                        concept_map[c_slug] = c_obj
                        db.add(
                            ReviewCard(
                                user_id=job.user_id,
                                course_id=course.id,
                                concept_id=c_obj.id,
                                front_prompt=f"Define and explain: {c_data.name}",
                                back_answer=c_data.definition,
                            )
                        )
                    db.add(LessonConcept(lesson_id=lesson.id, concept_id=concept_map[c_slug].id))

                for n_data in l_data.notes:
                    db.add(
                        Note(
                            user_id=job.user_id,
                            course_id=course.id,
                            lesson_id=lesson.id,
                            note_type=n_data.note_type,
                            title=n_data.title,
                            content=n_data.content,
                            is_ai_generated=True,
                        )
                    )

                quiz = Quiz(
                    lesson_id=lesson.id,
                    title=f"{lesson.title} — Check",
                    difficulty=cfg.get("quiz_difficulty", cfg.get("difficulty", "intermediate")),
                    pass_percent=70,
                )
                db.add(quiz)
                db.flush()

                for q_idx, q_data in enumerate(l_data.quiz_questions, start=1):
                    c_id = None
                    if q_data.concept_name:
                        c_slug = re.sub(r"[^a-z0-9]+", "-", q_data.concept_name.lower()).strip("-")
                        if c_slug in concept_map:
                            c_id = concept_map[c_slug].id
                    db.add(
                        QuizQuestion(
                            quiz_id=quiz.id,
                            concept_id=c_id,
                            order_index=q_idx,
                            question_type=q_data.question_type,
                            prompt=q_data.prompt,
                            options_json=q_data.options,
                            correct_answer=q_data.correct_answer,
                            rubric=q_data.rubric,
                            explanation=q_data.explanation,
                            source_timestamp_sec=q_data.source_timestamp_sec,
                        )
                    )

        # Build Placement Test from concepts
        concepts_list = list(concept_map.values())
        placement = PlacementTest(
            course_id=course.id,
            title=f"{course.title} — Placement Diagnostic",
            instructions="Answer these quick questions so we can skip lessons you already know.",
            total_questions=min(6, max(2, len(concepts_list))),
        )
        db.add(placement)
        db.flush()

        for idx, concept in enumerate(concepts_list[:6], start=1):
            distractors = [c.name for c in concepts_list if c.id != concept.id][:2]
            while len(distractors) < 2:
                distractors.append(f"Unrelated pattern {len(distractors) + 1}")
            options = [
                concept.definition[:140],
                f"A technique solely used for {distractors[0]} unrelated to {concept.name}.",
                f"An outdated fallback replaced by {distractors[1]}.",
            ]
            db.add(
                PlacementQuestion(
                    placement_test_id=placement.id,
                    concept_id=concept.id,
                    order_index=idx,
                    question_text=f"Which statement accurately describes '{concept.name}'?",
                    options_json=options,
                    correct_option_index=0,
                    explanation=concept.definition,
                )
            )

        job.course_id = course.id
        job.completed_at = utc_now()
        db.commit()

        # Index RAG chunks
        index_course_chunks(db, course)

        _update_job(db, job, step=13, status="completed")

    except Exception as exc:
        logger.exception("Course generation failed for job_id=%s", job_id)
        db.rollback()
        failed_job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if failed_job and failed_job.status != "canceled":
            failed_job.status = "failed"
            failed_job.error_message = str(exc)[:500]
            db.commit()
    finally:
        db.close()


def schedule_generation_job(job_id: str) -> None:
    try:
        loop = asyncio.get_running_loop()
        loop.create_task(run_generation_job(job_id))
    except RuntimeError:
        asyncio.run(run_generation_job(job_id))
