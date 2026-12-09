from typing import Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.ai.providers import AIService
from app.ai.rag import index_course_chunks, retrieve_relevant_chunks
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.rate_limit import rate_limiter
from app.core.responses import api_success
from app.models.auth import User
from app.models.community_ai import DocumentChunk, TutorConversation, TutorMessage
from app.models.course import Course, Lesson
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/tutor", tags=["AI Tutor"])


class TutorAskRequest(BaseModel):
    course_id: str
    lesson_id: Optional[str] = None
    conversation_id: Optional[str] = None
    message: str = Field(min_length=2, max_length=4000)


@router.get("/course/{course_id}")
def get_tutor_history(
    course_id: str,
    lesson_id: Optional[str] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Access denied.")

    q = db.query(TutorConversation).filter(
        TutorConversation.user_id == user.id,
        TutorConversation.course_id == course.id,
    )
    if lesson_id:
        q = q.filter(TutorConversation.lesson_id == lesson_id)
    conv = q.order_by(TutorConversation.updated_at.desc()).first()

    if not conv:
        return api_success(data={"conversation_id": None, "messages": []}, message="No conversation yet")

    return api_success(
        data={
            "conversation_id": conv.id,
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "citations": m.citations_json,
                    "created_at": m.created_at.isoformat(),
                }
                for m in conv.messages
            ],
        },
        message="Tutor conversation loaded",
    )


@router.post("/ask")
async def ask_tutor(
    payload: TutorAskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"tutor:{user.id}", max_requests=40, window_seconds=60)
    course = db.query(Course).filter(Course.id == payload.course_id, Course.deleted_at.is_(None)).first()
    if not course:
        raise NotFoundError("Course not found.")
    if course.owner_id != user.id:
        raise ForbiddenError("Access denied.")

    if payload.lesson_id:
        lesson = db.query(Lesson).filter(Lesson.id == payload.lesson_id, Lesson.course_id == course.id).first()
        if not lesson:
            raise NotFoundError("Lesson not found.")

    # Ensure chunks are indexed
    chunk_count = db.query(DocumentChunk).filter(DocumentChunk.course_id == course.id).count()
    if chunk_count == 0:
        index_course_chunks(db, course)

    conv = None
    if payload.conversation_id:
        conv = (
            db.query(TutorConversation)
            .filter(TutorConversation.id == payload.conversation_id, TutorConversation.user_id == user.id)
            .first()
        )
    if not conv:
        conv = TutorConversation(
            user_id=user.id,
            course_id=course.id,
            lesson_id=payload.lesson_id,
            title=payload.message[:80],
        )
        db.add(conv)
        db.flush()

    user_msg = TutorMessage(
        conversation_id=conv.id,
        role="user",
        content=payload.message.strip(),
        citations_json=[],
        token_count=len(payload.message.split()),
    )
    db.add(user_msg)
    db.flush()

    retrieved = retrieve_relevant_chunks(
        db=db,
        course_id=course.id,
        query=payload.message,
        lesson_id=payload.lesson_id,
        top_k=3,
    )
    citations = [
        {
            "source_label": c["source_label"],
            "timestamp_sec": c["timestamp_sec"],
            "snippet": c["snippet"],
        }
        for c in retrieved
    ]

    ai = AIService()
    context_str = "\n\n".join(
        f"[{c['source_label']}] {c['content']}" for c in retrieved
    )
    if ai.active_provider != "mock":
        sys_prompt = (
            "You are STUDYFORGE AI Tutor. Answer the student's question clearly, step by step, "
            "using ONLY the provided course context. Cite only source labels present in context; never invent citations."
        )
        usr_prompt = f"Course: {course.title}\n\nContext:\n{context_str}\n\nQuestion: {payload.message}"
        answer_text, _ = await ai.complete_text(
            sys_prompt,
            usr_prompt,
            operation="tutor",
            db=db,
            user_id=user.id,
            course_id=course.id,
        )
    else:
        if retrieved:
            top = retrieved[0]
            supporting = retrieved[1]["snippet"] if len(retrieved) > 1 else ""
            answer_text = (
                f"Based on **{top['source_label']}**:\n\n"
                f"{top['content']}\n\n"
                + (f"**Related context:** {supporting}\n\n" if supporting else "")
                + "**Next step:** Try summarizing this idea in your own words or test yourself with the lesson quiz."
            )
        else:
            answer_text = (
                f"I searched **{course.title}** for your question, but no matching lesson chunks were indexed yet. "
                "Try asking about a specific concept covered in the syllabus."
            )
        ai.log_mock_usage(db, user.id, course.id, "tutor", payload.message, answer_text)

    assistant_msg = TutorMessage(
        conversation_id=conv.id,
        role="assistant",
        content=answer_text,
        citations_json=citations,
        token_count=len(answer_text.split()),
    )
    db.add(assistant_msg)
    db.commit()

    return api_success(
        data={
            "conversation_id": conv.id,
            "message": {
                "id": assistant_msg.id,
                "role": "assistant",
                "content": assistant_msg.content,
                "citations": citations,
                "created_at": assistant_msg.created_at.isoformat(),
            },
        },
        message="Tutor response generated",
    )
