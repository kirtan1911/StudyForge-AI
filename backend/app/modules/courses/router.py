from typing import Literal, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.rate_limit import rate_limiter
from app.core.responses import api_success
from app.core.security import utc_now
from app.ingestion.pdf import extract_pdf_text
from app.ingestion.webpage import extract_webpage_text
from app.ingestion.youtube import inspect_youtube_source
from app.models.assessment import PlacementAttempt, PlacementTest
from app.models.auth import User
from app.models.course import (
    Course,
    CourseModule,
    CourseSource,
    GenerationJob,
    Lesson,
)
from app.models.learning import LearningProgress
from app.modules.auth.deps import get_current_user
from app.workers.course_generator import run_generation_job

router = APIRouter(prefix="/courses", tags=["Courses"])


class InspectUrlRequest(BaseModel):
    source_type: Literal["youtube", "webpage"]
    url: str = Field(min_length=8, max_length=1024)


class CreateGenerationJobRequest(BaseModel):
    source_type: Literal["youtube_video", "youtube_playlist", "pdf", "text", "webpage"]
    source_url: Optional[str] = Field(default=None, max_length=1024)
    raw_text: Optional[str] = Field(default=None, max_length=250_000)
    author_or_channel: Optional[str] = Field(default=None, max_length=160)
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    difficulty: Literal["beginner", "intermediate", "advanced"] = "beginner"
    language: str = Field(default="English", min_length=2, max_length=48)
    learning_goal: str = Field(default="", max_length=255)
    daily_study_minutes: Literal[30, 60, 90, 120] = 60
    preferred_style: Literal["balanced", "visual", "practical", "deep_dive"] = "balanced"
    num_lessons: int = Field(default=4, ge=2, le=12)
    quiz_difficulty: Literal["beginner", "intermediate", "advanced"] = "intermediate"
    category: str = Field(default="Programming & AI", max_length=64)


class UpdateCourseRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    category: Optional[str] = Field(default=None, max_length=64)


def _get_owned_course(db: Session, course_id: str, user_id: str) -> Course:
    course = (
        db.query(Course)
        .filter(Course.id == course_id, Course.deleted_at.is_(None))
        .first()
    )
    if not course:
        raise NotFoundError("Course not found.")
    if course.owner_id != user_id:
        raise ForbiddenError("You do not have permission to access this course.")
    return course


@router.post("/inspect-url")
async def inspect_url(
    payload: InspectUrlRequest,
    user: User = Depends(get_current_user),
):
    rate_limiter.check(f"inspect:{user.id}", max_requests=30, window_seconds=60)
    if payload.source_type == "youtube":
        res = await inspect_youtube_source(payload.url)
        return api_success(
            data={
                "source_type": res.source_type,
                "canonical_url": res.canonical_url,
                "video_id": res.video_id,
                "playlist_id": res.playlist_id,
                "title": res.title,
                "author_or_channel": res.author_or_channel,
                "thumbnail_url": res.thumbnail_url,
                "duration_seconds": res.duration_seconds,
                "transcript_available": res.transcript_available,
                "transcript_notice": res.transcript_notice,
                "preview_text": res.raw_text[:800],
            },
            message="YouTube source inspected",
        )
    page = await extract_webpage_text(payload.url)
    return api_success(
        data={
            "source_type": "webpage",
            "canonical_url": page["canonical_url"],
            "title": page["title"],
            "author_or_channel": "Web Article",
            "transcript_available": True,
            "transcript_notice": "Webpage text extracted successfully.",
            "preview_text": page["raw_text"][:800],
        },
        message="Webpage inspected",
    )


@router.post("/inspect-pdf")
async def inspect_pdf(
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    rate_limiter.check(f"upload:{user.id}", max_requests=15, window_seconds=60)
    extracted = await extract_pdf_text(file, settings)
    return api_success(
        data={
            "source_type": "pdf",
            "title": extracted["title"],
            "filename": extracted["filename"],
            "page_count": extracted["page_count"],
            "raw_text": extracted["raw_text"],
            "preview_text": extracted["raw_text"][:800],
        },
        message="PDF extracted successfully",
    )


@router.post("/generate")
async def start_generation(
    payload: CreateGenerationJobRequest,
    background_tasks: BackgroundTasks,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"generate:{user.id}", max_requests=12, window_seconds=60)
    if payload.source_type in {"youtube_video", "youtube_playlist", "webpage"} and not payload.source_url:
        raise ValidationAppError("source_url is required for YouTube and webpage courses.")
    if payload.source_type in {"pdf", "text"} and len((payload.raw_text or "").strip()) < 40:
        raise ValidationAppError("Please provide at least 40 characters of educational content.")

    if idempotency_key:
        existing = (
            db.query(GenerationJob)
            .filter(
                GenerationJob.idempotency_key == idempotency_key,
                GenerationJob.user_id == user.id,
            )
            .first()
        )
        if existing:
            return api_success(data=_serialize_job(existing), message="Generation job retrieved")

    job = GenerationJob(
        user_id=user.id,
        idempotency_key=idempotency_key,
        status="queued",
        current_step=0,
        current_step_label="Queued for generation",
        progress_percent=0,
        config_json=payload.model_dump(),
        checkpoint_data={},
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    background_tasks.add_task(run_generation_job, job.id)
    return api_success(data=_serialize_job(job), message="Course generation started", status_code=202)


def _serialize_job(job: GenerationJob) -> dict:
    return {
        "id": job.id,
        "course_id": job.course_id,
        "status": job.status,
        "current_step": job.current_step,
        "current_step_label": job.current_step_label,
        "progress_percent": job.progress_percent,
        "error_message": job.error_message,
        "created_at": job.created_at.isoformat(),
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


@router.get("/jobs")
def list_jobs(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    jobs = (
        db.query(GenerationJob)
        .filter(GenerationJob.user_id == user.id)
        .order_by(GenerationJob.created_at.desc())
        .limit(20)
        .all()
    )
    return api_success(data=[_serialize_job(j) for j in jobs], message="Generation jobs listed")


@router.get("/jobs/{job_id}")
def get_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
    if not job:
        raise NotFoundError("Generation job not found.")
    if job.user_id != user.id:
        raise ForbiddenError("Access denied.")
    return api_success(data=_serialize_job(job), message="Generation job status")


@router.post("/jobs/{job_id}/pause")
def pause_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
    if not job or job.user_id != user.id:
        raise NotFoundError("Generation job not found.")
    if job.status in {"completed", "canceled", "failed"}:
        raise ConflictError(f"Cannot pause a job in '{job.status}' state.")
    job.status = "paused"
    db.commit()
    return api_success(data=_serialize_job(job), message="Generation paused")


@router.post("/jobs/{job_id}/cancel")
def cancel_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
    if not job or job.user_id != user.id:
        raise NotFoundError("Generation job not found.")
    if job.status == "completed":
        raise ConflictError("Completed jobs cannot be canceled.")
    job.status = "canceled"
    db.commit()
    return api_success(data=_serialize_job(job), message="Generation canceled")


@router.post("/jobs/{job_id}/resume")
def resume_job(
    job_id: str,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
    if not job or job.user_id != user.id:
        raise NotFoundError("Generation job not found.")
    if job.status == "completed":
        return api_success(data=_serialize_job(job), message="Job already completed")
    if job.status == "canceled":
        raise ConflictError("Canceled jobs cannot be resumed.")
    job.status = "queued"
    job.error_message = None
    db.commit()
    background_tasks.add_task(run_generation_job, job.id)
    return api_success(data=_serialize_job(job), message="Generation resumed", status_code=202)


@router.get("")
def list_courses(
    q: Optional[str] = Query(default=None, max_length=120),
    difficulty: Optional[str] = Query(default=None),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=12, ge=1, le=50),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Course).filter(Course.owner_id == user.id, Course.deleted_at.is_(None))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Course.title.ilike(like), Course.description.ilike(like)))
    if difficulty in {"beginner", "intermediate", "advanced"}:
        query = query.filter(Course.difficulty == difficulty)

    total = query.count()
    courses = (
        query.order_by(Course.created_at.desc())
        .offset((page - 1) * limit)
        .limit(limit)
        .all()
    )
    items = []
    for c in courses:
        lessons = db.query(Lesson).filter(Lesson.course_id == c.id).all()
        total_lessons = len(lessons)
        done_count = (
            db.query(LearningProgress)
            .filter(
                LearningProgress.user_id == user.id,
                LearningProgress.course_id == c.id,
                LearningProgress.status.in_(["completed", "skipped_by_placement"]),
            )
            .count()
        )
        pct = int((done_count / total_lessons) * 100) if total_lessons else 0
        src = db.query(CourseSource).filter(CourseSource.course_id == c.id).first()
        items.append(
            {
                "id": c.id,
                "title": c.title,
                "slug": c.slug,
                "description": c.description,
                "difficulty": c.difficulty,
                "category": c.category,
                "thumbnail_url": c.thumbnail_url,
                "estimated_total_minutes": c.estimated_total_minutes,
                "visibility": c.visibility,
                "status": c.status,
                "source_type": src.source_type if src else "text",
                "total_lessons": total_lessons,
                "completed_lessons": done_count,
                "progress_percent": pct,
                "created_at": c.created_at.isoformat(),
            }
        )

    return api_success(
        data={"items": items, "total": total, "page": page, "limit": limit},
        message="Courses fetched",
    )


@router.get("/{course_id}")
def get_course_detail(
    course_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = _get_owned_course(db, course_id, user.id)
    src = db.query(CourseSource).filter(CourseSource.course_id == course.id).first()
    modules = (
        db.query(CourseModule)
        .filter(CourseModule.course_id == course.id)
        .order_by(CourseModule.order_index)
        .all()
    )
    progress_rows = (
        db.query(LearningProgress)
        .filter(LearningProgress.user_id == user.id, LearningProgress.course_id == course.id)
        .all()
    )
    prog_map = {p.lesson_id: p for p in progress_rows}

    placement = db.query(PlacementTest).filter(PlacementTest.course_id == course.id).first()
    latest_attempt = None
    if placement:
        latest_attempt = (
            db.query(PlacementAttempt)
            .filter(
                PlacementAttempt.placement_test_id == placement.id,
                PlacementAttempt.user_id == user.id,
            )
            .order_by(PlacementAttempt.completed_at.desc())
            .first()
        )

    total_lessons = 0
    completed_lessons = 0
    remaining_minutes = 0
    modules_payload = []

    for mod in modules:
        lessons = (
            db.query(Lesson)
            .filter(Lesson.module_id == mod.id)
            .order_by(Lesson.order_index)
            .all()
        )
        lesson_items = []
        for l in lessons:
            total_lessons += 1
            p = prog_map.get(l.id)
            st = p.status if p else "not_started"
            if st in {"completed", "skipped_by_placement"}:
                completed_lessons += 1
            else:
                remaining_minutes += l.estimated_minutes
            lesson_items.append(
                {
                    "id": l.id,
                    "order_index": l.order_index,
                    "title": l.title,
                    "summary": l.summary,
                    "estimated_minutes": l.estimated_minutes,
                    "source_start_sec": l.source_start_sec,
                    "source_end_sec": l.source_end_sec,
                    "status": st,
                }
            )
        modules_payload.append(
            {
                "id": mod.id,
                "order_index": mod.order_index,
                "title": mod.title,
                "description": mod.description,
                "estimated_minutes": mod.estimated_minutes,
                "lessons": lesson_items,
            }
        )

    return api_success(
        data={
            "id": course.id,
            "title": course.title,
            "slug": course.slug,
            "description": course.description,
            "difficulty": course.difficulty,
            "language": course.language,
            "learning_goal": course.learning_goal,
            "category": course.category,
            "thumbnail_url": course.thumbnail_url,
            "estimated_total_minutes": course.estimated_total_minutes,
            "remaining_minutes": remaining_minutes,
            "visibility": course.visibility,
            "status": course.status,
            "total_lessons": total_lessons,
            "completed_lessons": completed_lessons,
            "progress_percent": int((completed_lessons / total_lessons) * 100) if total_lessons else 0,
            "source": {
                "source_type": src.source_type,
                "source_url": src.source_url,
                "author_or_channel": src.author_or_channel,
                "transcript_available": bool((src.metadata_json or {}).get("transcript_available")),
            }
            if src
            else None,
            "placement_test": {
                "id": placement.id,
                "total_questions": placement.total_questions,
                "completed": latest_attempt is not None,
                "score_percent": latest_attempt.score_percent if latest_attempt else None,
                "skipped_count": len(latest_attempt.skipped_lesson_ids) if latest_attempt else 0,
            }
            if placement
            else None,
            "modules": modules_payload,
        },
        message="Course loaded",
    )


@router.patch("/{course_id}")
def update_course(
    course_id: str,
    payload: UpdateCourseRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = _get_owned_course(db, course_id, user.id)
    if payload.title is not None:
        course.title = payload.title.strip()
    if payload.description is not None:
        course.description = payload.description.strip()
    if payload.category is not None:
        course.category = payload.category.strip()
    db.commit()
    return api_success(data={"id": course.id, "title": course.title}, message="Course updated")


@router.delete("/{course_id}")
def delete_course(
    course_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = _get_owned_course(db, course_id, user.id)
    course.deleted_at = utc_now()
    db.commit()
    return api_success(data=None, message="Course deleted")
