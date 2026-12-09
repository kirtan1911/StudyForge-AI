from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.responses import api_success
from app.models.assessment import QuizAttempt
from app.models.auth import User
from app.models.community_ai import AIUsage
from app.models.course import Course, Lesson
from app.models.learning import LearningProgress, StudySession
from app.modules.auth.deps import get_current_user

router = APIRouter(tags=["Analytics & Usage"])


@router.get("/analytics/overview")
def get_analytics(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    today = date.today()
    days = [today - timedelta(days=i) for i in range(6, -1, -1)]
    day_minutes = {d.isoformat(): 0 for d in days}

    sessions = db.query(StudySession).filter(StudySession.user_id == user.id).all()
    for s in sessions:
        key = s.started_at.date().isoformat()
        if key in day_minutes:
            day_minutes[key] += round(s.duration_seconds / 60)

    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user.id)
        .order_by(QuizAttempt.submitted_at.asc())
        .all()
    )
    weak_counts: dict[str, int] = {}
    for a in attempts:
        for topic in a.weak_topics or []:
            weak_counts[topic] = weak_counts.get(topic, 0) + 1

    courses = (
        db.query(Course)
        .filter(Course.owner_id == user.id, Course.deleted_at.is_(None))
        .all()
    )
    course_breakdown = []
    for c in courses:
        total_l = db.query(Lesson).filter(Lesson.course_id == c.id).count()
        done_l = (
            db.query(LearningProgress)
            .filter(
                LearningProgress.user_id == user.id,
                LearningProgress.course_id == c.id,
                LearningProgress.status.in_(["completed", "skipped_by_placement"]),
            )
            .count()
        )
        course_breakdown.append(
            {
                "course_id": c.id,
                "title": c.title,
                "completed_lessons": done_l,
                "total_lessons": total_l,
                "progress_percent": int((done_l / total_l) * 100) if total_l else 0,
            }
        )

    return api_success(
        data={
            "daily_study_minutes": [
                {"date": d, "minutes": mins} for d, mins in day_minutes.items()
            ],
            "quiz_trend": [
                {
                    "attempt_id": a.id,
                    "score_percent": a.score_percent,
                    "submitted_at": a.submitted_at.isoformat(),
                }
                for a in attempts[-12:]
            ],
            "weak_topics": [
                {"topic": k, "misses": v}
                for k, v in sorted(weak_counts.items(), key=lambda x: x[1], reverse=True)
            ],
            "course_breakdown": course_breakdown,
        },
        message="Learning analytics loaded",
    )


@router.get("/usage/ai")
def get_ai_usage(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = (
        db.query(AIUsage)
        .filter(AIUsage.user_id == user.id)
        .order_by(AIUsage.created_at.desc())
        .limit(50)
        .all()
    )
    total_tokens = sum(r.total_tokens for r in rows)
    return api_success(
        data={
            "total_tokens": total_tokens,
            "total_requests": len(rows),
            "recent": [
                {
                    "id": r.id,
                    "provider": r.provider,
                    "model": r.model,
                    "operation": r.operation,
                    "total_tokens": r.total_tokens,
                    "latency_ms": r.latency_ms,
                    "created_at": r.created_at.isoformat(),
                }
                for r in rows[:20]
            ],
        },
        message="AI usage telemetry loaded",
    )
