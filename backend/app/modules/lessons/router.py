from typing import Literal, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.assessment import Quiz
from app.models.auth import User
from app.models.course import Course, CourseSource, Lesson, LessonConcept, LessonContent
from app.models.learning import LearningProgress, Note, StudySession, TimestampNote
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/lessons", tags=["Lessons"])


class ProgressUpdateRequest(BaseModel):
    status: Literal["not_started", "in_progress", "completed", "skipped_by_placement"]
    progress_percent: int = Field(default=100, ge=0, le=100)
    last_position_sec: int = Field(default=0, ge=0)
    study_seconds: int = Field(default=0, ge=0, le=14400)


@router.get("/{lesson_id}")
def get_lesson_detail(
    lesson_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lesson = db.query(Lesson).filter(Lesson.id == lesson_id).first()
    if not lesson:
        raise NotFoundError("Lesson not found.")
    course = db.query(Course).filter(Course.id == lesson.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("You do not have access to this lesson.")

    content = db.query(LessonContent).filter(LessonContent.lesson_id == lesson.id).first()
    source = db.query(CourseSource).filter(CourseSource.course_id == course.id).first()
    quiz = db.query(Quiz).filter(Quiz.lesson_id == lesson.id).first()
    progress = (
        db.query(LearningProgress)
        .filter(LearningProgress.user_id == user.id, LearningProgress.lesson_id == lesson.id)
        .first()
    )

    all_lessons = (
        db.query(Lesson)
        .filter(Lesson.course_id == course.id)
        .order_by(Lesson.order_index)
        .all()
    )
    prev_lesson = None
    next_lesson = None
    for idx, l in enumerate(all_lessons):
        if l.id == lesson.id:
            if idx > 0:
                prev_lesson = {"id": all_lessons[idx - 1].id, "title": all_lessons[idx - 1].title}
            if idx + 1 < len(all_lessons):
                next_lesson = {"id": all_lessons[idx + 1].id, "title": all_lessons[idx + 1].title}
            break

    concepts = [
        {
            "id": lc.concept.id,
            "name": lc.concept.name,
            "definition": lc.concept.definition,
            "importance_level": lc.concept.importance_level,
        }
        for lc in db.query(LessonConcept).filter(LessonConcept.lesson_id == lesson.id).all()
        if lc.concept
    ]

    notes = (
        db.query(Note)
        .filter(
            Note.user_id == user.id,
            Note.lesson_id == lesson.id,
            Note.deleted_at.is_(None),
        )
        .order_by(Note.is_pinned.desc(), Note.updated_at.desc())
        .all()
    )
    ts_notes = (
        db.query(TimestampNote)
        .filter(TimestampNote.user_id == user.id, TimestampNote.lesson_id == lesson.id)
        .order_by(TimestampNote.timestamp_sec.asc())
        .all()
    )

    return api_success(
        data={
            "id": lesson.id,
            "course_id": course.id,
            "course_title": course.title,
            "module_id": lesson.module_id,
            "order_index": lesson.order_index,
            "title": lesson.title,
            "summary": lesson.summary,
            "estimated_minutes": lesson.estimated_minutes,
            "source_start_sec": lesson.source_start_sec,
            "source_end_sec": lesson.source_end_sec,
            "source_reference": lesson.source_reference,
            "source": {
                "source_type": source.source_type if source else "text",
                "source_url": source.source_url if source else None,
                "external_id": source.external_id if source else None,
                "author_or_channel": source.author_or_channel if source else None,
            },
            "content": {
                "learning_objectives": content.learning_objectives if content else [],
                "simple_explanation": content.simple_explanation if content else "",
                "detailed_explanation": content.detailed_explanation if content else "",
                "examples": content.examples if content else [],
                "key_takeaways": content.key_takeaways if content else [],
            },
            "concepts": concepts,
            "quiz_id": quiz.id if quiz else None,
            "progress": {
                "status": progress.status if progress else "not_started",
                "progress_percent": progress.progress_percent if progress else 0,
                "last_position_sec": progress.last_position_sec if progress else 0,
            },
            "previous_lesson": prev_lesson,
            "next_lesson": next_lesson,
            "notes": [
                {
                    "id": n.id,
                    "note_type": n.note_type,
                    "title": n.title,
                    "content": n.content,
                    "is_ai_generated": n.is_ai_generated,
                    "is_pinned": n.is_pinned,
                    "updated_at": n.updated_at.isoformat(),
                }
                for n in notes
            ],
            "timestamp_notes": [
                {
                    "id": tn.id,
                    "timestamp_sec": tn.timestamp_sec,
                    "label": tn.label,
                    "content": tn.content,
                    "is_pinned": tn.is_pinned,
                }
                for tn in ts_notes
            ],
        },
        message="Lesson loaded",
    )


@router.post("/{lesson_id}/progress")
def update_lesson_progress(
    lesson_id: str,
    payload: ProgressUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lesson = db.query(Lesson).filter(Lesson.id == lesson_id).first()
    if not lesson:
        raise NotFoundError("Lesson not found.")
    course = db.query(Course).filter(Course.id == lesson.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Access denied.")

    prog = (
        db.query(LearningProgress)
        .filter(LearningProgress.user_id == user.id, LearningProgress.lesson_id == lesson.id)
        .first()
    )
    if not prog:
        prog = LearningProgress(
            user_id=user.id,
            course_id=course.id,
            lesson_id=lesson.id,
        )
        db.add(prog)

    prog.status = payload.status
    prog.progress_percent = 100 if payload.status == "completed" else payload.progress_percent
    prog.last_position_sec = payload.last_position_sec
    if payload.status == "completed" and not prog.completed_at:
        prog.completed_at = utc_now()

    logged_seconds = payload.study_seconds
    if payload.status == "completed" and logged_seconds == 0:
        logged_seconds = lesson.estimated_minutes * 60

    if logged_seconds > 0:
        db.add(
            StudySession(
                user_id=user.id,
                course_id=course.id,
                lesson_id=lesson.id,
                duration_seconds=logged_seconds,
                activity_type="lesson",
                ended_at=utc_now(),
            )
        )

    db.commit()
    return api_success(
        data={
            "lesson_id": lesson.id,
            "status": prog.status,
            "progress_percent": prog.progress_percent,
        },
        message="Lesson progress saved",
    )
