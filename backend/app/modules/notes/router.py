from typing import List, Literal, Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.auth import User
from app.models.course import Course, Lesson
from app.models.learning import Note, TimestampNote
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/notes", tags=["Notes"])


class CreateNoteRequest(BaseModel):
    course_id: str
    lesson_id: Optional[str] = None
    note_type: Literal[
        "summary", "detailed", "definition", "key_point", "example", "revision", "personal"
    ] = "personal"
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=50_000)
    is_pinned: bool = False
    tags: List[str] = Field(default_factory=list)


class UpdateNoteRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=200)
    content: Optional[str] = Field(default=None, max_length=50_000)
    note_type: Optional[
        Literal["summary", "detailed", "definition", "key_point", "example", "revision", "personal"]
    ] = None
    is_pinned: Optional[bool] = None
    tags: Optional[List[str]] = None


class CreateTimestampNoteRequest(BaseModel):
    course_id: str
    lesson_id: str
    timestamp_sec: int = Field(ge=0, le=86400)
    label: str = Field(default="", max_length=120)
    content: str = Field(min_length=1, max_length=10_000)
    is_pinned: bool = False


def _serialize_note(n: Note, course_title: str = "") -> dict:
    return {
        "id": n.id,
        "course_id": n.course_id,
        "course_title": course_title,
        "lesson_id": n.lesson_id,
        "note_type": n.note_type,
        "title": n.title,
        "content": n.content,
        "is_ai_generated": n.is_ai_generated,
        "is_pinned": n.is_pinned,
        "tags": n.tags_json or [],
        "created_at": n.created_at.isoformat(),
        "updated_at": n.updated_at.isoformat(),
    }


@router.get("")
def list_notes(
    q: Optional[str] = Query(default=None, max_length=120),
    course_id: Optional[str] = Query(default=None),
    note_type: Optional[str] = Query(default=None),
    pinned_only: bool = Query(default=False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    query = db.query(Note).filter(Note.user_id == user.id, Note.deleted_at.is_(None))
    if course_id:
        query = query.filter(Note.course_id == course_id)
    if note_type:
        query = query.filter(Note.note_type == note_type)
    if pinned_only:
        query = query.filter(Note.is_pinned.is_(True))
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Note.title.ilike(like), Note.content.ilike(like)))

    notes = query.order_by(Note.is_pinned.desc(), Note.updated_at.desc()).all()
    course_titles = {
        c.id: c.title
        for c in db.query(Course).filter(Course.owner_id == user.id).all()
    }
    ts_query = db.query(TimestampNote).filter(TimestampNote.user_id == user.id)
    if course_id:
        ts_query = ts_query.filter(TimestampNote.course_id == course_id)
    ts_notes = ts_query.order_by(TimestampNote.timestamp_sec.asc()).all()

    return api_success(
        data={
            "notes": [_serialize_note(n, course_titles.get(n.course_id, "")) for n in notes],
            "timestamp_notes": [
                {
                    "id": tn.id,
                    "course_id": tn.course_id,
                    "course_title": course_titles.get(tn.course_id, ""),
                    "lesson_id": tn.lesson_id,
                    "timestamp_sec": tn.timestamp_sec,
                    "label": tn.label,
                    "content": tn.content,
                    "is_pinned": tn.is_pinned,
                }
                for tn in ts_notes
            ],
        },
        message="Notes retrieved",
    )


@router.post("")
def create_note(
    payload: CreateNoteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Invalid course ownership.")
    if payload.lesson_id:
        lesson = db.query(Lesson).filter(Lesson.id == payload.lesson_id, Lesson.course_id == course.id).first()
        if not lesson:
            raise NotFoundError("Lesson not found in this course.")

    note = Note(
        user_id=user.id,
        course_id=course.id,
        lesson_id=payload.lesson_id,
        note_type=payload.note_type,
        title=payload.title.strip(),
        content=payload.content,
        is_ai_generated=False,
        is_pinned=payload.is_pinned,
        tags_json=payload.tags[:10],
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return api_success(data=_serialize_note(note, course.title), message="Note saved", status_code=201)


@router.patch("/{note_id}")
def update_note(
    note_id: str,
    payload: UpdateNoteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.deleted_at.is_(None)).first()
    if not note:
        raise NotFoundError("Note not found.")
    if note.user_id != user.id:
        raise ForbiddenError("Access denied.")

    if payload.title is not None:
        note.title = payload.title.strip()
    if payload.content is not None:
        note.content = payload.content
    if payload.note_type is not None:
        note.note_type = payload.note_type
    if payload.is_pinned is not None:
        note.is_pinned = payload.is_pinned
    if payload.tags is not None:
        note.tags_json = payload.tags[:10]

    db.commit()
    db.refresh(note)
    return api_success(data=_serialize_note(note), message="Note updated")


@router.delete("/{note_id}")
def delete_note(
    note_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    note = db.query(Note).filter(Note.id == note_id, Note.deleted_at.is_(None)).first()
    if not note or note.user_id != user.id:
        raise NotFoundError("Note not found.")
    note.deleted_at = utc_now()
    db.commit()
    return api_success(data=None, message="Note deleted")


@router.post("/timestamps")
def create_timestamp_note(
    payload: CreateTimestampNoteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Access denied.")
    lesson = db.query(Lesson).filter(Lesson.id == payload.lesson_id, Lesson.course_id == course.id).first()
    if not lesson:
        raise NotFoundError("Lesson not found.")

    tn = TimestampNote(
        user_id=user.id,
        course_id=course.id,
        lesson_id=lesson.id,
        timestamp_sec=payload.timestamp_sec,
        label=payload.label.strip(),
        content=payload.content.strip(),
        is_pinned=payload.is_pinned,
    )
    db.add(tn)
    db.commit()
    db.refresh(tn)
    return api_success(
        data={
            "id": tn.id,
            "course_id": tn.course_id,
            "lesson_id": tn.lesson_id,
            "timestamp_sec": tn.timestamp_sec,
            "label": tn.label,
            "content": tn.content,
            "is_pinned": tn.is_pinned,
        },
        message="Timestamp note saved",
        status_code=201,
    )


@router.delete("/timestamps/{ts_note_id}")
def delete_timestamp_note(
    ts_note_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    tn = db.query(TimestampNote).filter(TimestampNote.id == ts_note_id).first()
    if not tn or tn.user_id != user.id:
        raise NotFoundError("Timestamp note not found.")
    db.delete(tn)
    db.commit()
    return api_success(data=None, message="Timestamp note deleted")


@router.get("/export/markdown")
def export_notes_markdown(
    course_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Note).filter(Note.user_id == user.id, Note.deleted_at.is_(None))
    if course_id:
        q = q.filter(Note.course_id == course_id)
    notes = q.order_by(Note.created_at.asc()).all()
    lines = ["# STUDYFORGE AI — Exported Study Notes\n"]
    for n in notes:
        lines.append(f"## {n.title} ({n.note_type})\n\n{n.content}\n")
    return PlainTextResponse(
        content="\n".join(lines),
        media_type="text/markdown",
        headers={"Content-Disposition": 'attachment; filename="studyforge-notes.md"'},
    )
