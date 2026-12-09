from datetime import timedelta
from typing import Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.auth import User
from app.models.course import Course
from app.models.learning import ReviewCard, ReviewHistory, StudySession
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/reviews", tags=["Reviews"])


class CreateReviewCardRequest(BaseModel):
    course_id: str
    front_prompt: str = Field(min_length=3, max_length=1000)
    back_answer: str = Field(min_length=2, max_length=2000)


class SubmitReviewRequest(BaseModel):
    quality_rating: int = Field(ge=0, le=5)


@router.get("")
def list_review_cards(
    due_only: bool = Query(default=False),
    course_id: Optional[str] = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = utc_now()
    query = db.query(ReviewCard).filter(ReviewCard.user_id == user.id)
    if course_id:
        query = query.filter(ReviewCard.course_id == course_id)
    if due_only:
        query = query.filter(ReviewCard.due_at <= now)

    cards = query.order_by(ReviewCard.due_at.asc()).all()
    course_map = {
        c.id: c.title
        for c in db.query(Course).filter(Course.owner_id == user.id, Course.deleted_at.is_(None)).all()
    }
    due_count = sum(
        1
        for c in cards
        if (c.due_at if c.due_at.tzinfo else c.due_at.replace(tzinfo=now.tzinfo)) <= now
    )

    return api_success(
        data={
            "due_count": due_count,
            "total_count": len(cards),
            "cards": [
                {
                    "id": c.id,
                    "course_id": c.course_id,
                    "course_title": course_map.get(c.course_id, ""),
                    "front_prompt": c.front_prompt,
                    "back_answer": c.back_answer,
                    "ease_factor": round(c.ease_factor, 2),
                    "interval_days": c.interval_days,
                    "repetitions": c.repetitions,
                    "due_at": c.due_at.isoformat(),
                    "is_due": (c.due_at if c.due_at.tzinfo else c.due_at.replace(tzinfo=now.tzinfo)) <= now,
                }
                for c in cards
            ],
        },
        message="Review cards loaded",
    )


@router.post("")
def create_review_card(
    payload: CreateReviewCardRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == payload.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Invalid course.")

    card = ReviewCard(
        user_id=user.id,
        course_id=course.id,
        front_prompt=payload.front_prompt.strip(),
        back_answer=payload.back_answer.strip(),
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return api_success(
        data={"id": card.id, "front_prompt": card.front_prompt, "due_at": card.due_at.isoformat()},
        message="Flashcard created",
        status_code=201,
    )


@router.post("/{card_id}/review")
def submit_card_review(
    card_id: str,
    payload: SubmitReviewRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    card = db.query(ReviewCard).filter(ReviewCard.id == card_id).first()
    if not card:
        raise NotFoundError("Flashcard not found.")
    if card.user_id != user.id:
        raise ForbiddenError("Access denied.")

    q = payload.quality_rating
    prev_interval = card.interval_days

    if q < 3:
        card.repetitions = 0
        card.interval_days = 1
    else:
        if card.repetitions == 0:
            card.interval_days = 1
        elif card.repetitions == 1:
            card.interval_days = 6
        else:
            card.interval_days = max(1, round(card.interval_days * card.ease_factor))
        card.repetitions += 1

    ef = card.ease_factor + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02))
    card.ease_factor = max(1.3, round(ef, 2))
    now = utc_now()
    card.last_reviewed_at = now
    card.due_at = now + timedelta(days=card.interval_days)

    db.add(
        ReviewHistory(
            review_card_id=card.id,
            user_id=user.id,
            quality_rating=q,
            previous_interval=prev_interval,
            new_interval=card.interval_days,
        )
    )
    db.add(
        StudySession(
            user_id=user.id,
            course_id=card.course_id,
            duration_seconds=30,
            activity_type="review",
            ended_at=now,
        )
    )
    db.commit()

    return api_success(
        data={
            "id": card.id,
            "interval_days": card.interval_days,
            "ease_factor": card.ease_factor,
            "due_at": card.due_at.isoformat(),
        },
        message="Review recorded",
    )
