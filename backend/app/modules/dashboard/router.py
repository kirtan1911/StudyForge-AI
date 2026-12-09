from datetime import date, timedelta
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.assessment import Quiz, QuizAttempt
from app.models.auth import User
from app.models.course import Course, Lesson
from app.models.learning import LearningProgress, ReviewCard, StudySession, StudyTask
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _calculate_streak_days(session_dates: set[date]) -> int:
    if not session_dates:
        return 0
    today = date.today()
    cur = today if today in session_dates else (today - timedelta(days=1))
    if cur not in session_dates:
        return 0
    streak = 0
    while cur in session_dates:
        streak += 1
        cur -= timedelta(days=1)
    return streak


@router.get("/overview")
def get_dashboard_overview(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = utc_now()
    today = date.today()

    courses = (
        db.query(Course)
        .filter(Course.owner_id == user.id, Course.deleted_at.is_(None))
        .order_by(Course.updated_at.desc())
        .all()
    )

    active_courses = 0
    completed_courses = 0
    continue_course = None

    for c in courses:
        lessons = db.query(Lesson).filter(Lesson.course_id == c.id).order_by(Lesson.order_index).all()
        total_l = len(lessons)
        progs = (
            db.query(LearningProgress)
            .filter(LearningProgress.user_id == user.id, LearningProgress.course_id == c.id)
            .all()
        )
        prog_map = {p.lesson_id: p for p in progs}
        done_l = sum(
            1 for p in progs if p.status in {"completed", "skipped_by_placement"}
        )
        if total_l > 0 and done_l >= total_l:
            completed_courses += 1
        elif c.status == "ready":
            active_courses += 1

        if not continue_course and c.status == "ready" and total_l > 0:
            next_lesson = next(
                (
                    l
                    for l in lessons
                    if (prog_map.get(l.id).status if prog_map.get(l.id) else "not_started")
                    not in {"completed", "skipped_by_placement"}
                ),
                lessons[0],
            )
            continue_course = {
                "course_id": c.id,
                "title": c.title,
                "thumbnail_url": c.thumbnail_url,
                "progress_percent": int((done_l / total_l) * 100),
                "last_lesson_id": next_lesson.id,
                "last_lesson_title": next_lesson.title,
            }

    sessions = db.query(StudySession).filter(StudySession.user_id == user.id).all()
    total_learning_minutes = round(sum(s.duration_seconds for s in sessions) / 60)
    session_dates = {s.started_at.date() for s in sessions}
    current_streak = _calculate_streak_days(session_dates)

    lessons_completed = (
        db.query(LearningProgress)
        .filter(
            LearningProgress.user_id == user.id,
            LearningProgress.status == "completed",
        )
        .count()
    )

    quiz_attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.user_id == user.id)
        .order_by(QuizAttempt.submitted_at.desc())
        .all()
    )
    avg_quiz_score = (
        round(sum(a.score_percent for a in quiz_attempts) / len(quiz_attempts), 1)
        if quiz_attempts
        else None
    )

    today_tasks = (
        db.query(StudyTask)
        .filter(StudyTask.user_id == user.id, StudyTask.scheduled_date == today)
        .order_by(StudyTask.created_at.asc())
        .all()
    )

    due_cards = (
        db.query(ReviewCard)
        .filter(ReviewCard.user_id == user.id, ReviewCard.due_at <= now)
        .order_by(ReviewCard.due_at.asc())
        .limit(6)
        .all()
    )
    due_total = (
        db.query(ReviewCard)
        .filter(ReviewCard.user_id == user.id, ReviewCard.due_at <= now)
        .count()
    )

    # Recent activity from real DB events
    recent_activity = []
    for c in courses[:3]:
        recent_activity.append(
            {
                "type": "course_created",
                "title": f"Course created: {c.title}",
                "timestamp": c.created_at.isoformat(),
            }
        )
    for qa in quiz_attempts[:3]:
        qz = db.query(Quiz).filter(Quiz.id == qa.quiz_id).first()
        recent_activity.append(
            {
                "type": "quiz_completed",
                "title": f"Quiz scored {qa.score_percent}% — {qz.title if qz else 'Lesson Quiz'}",
                "timestamp": qa.submitted_at.isoformat(),
            }
        )
    recent_progs = (
        db.query(LearningProgress)
        .filter(LearningProgress.user_id == user.id, LearningProgress.status == "completed")
        .order_by(LearningProgress.completed_at.desc())
        .limit(3)
        .all()
    )
    for rp in recent_progs:
        l = db.query(Lesson).filter(Lesson.id == rp.lesson_id).first()
        if rp.completed_at:
            recent_activity.append(
                {
                    "type": "lesson_completed",
                    "title": f"Completed lesson: {l.title if l else 'Lesson'}",
                    "timestamp": rp.completed_at.isoformat(),
                }
            )
    recent_activity.sort(key=lambda x: x["timestamp"], reverse=True)

    return api_success(
        data={
            "is_new_learner": len(courses) == 0,
            "today_iso": today.isoformat(),
            "stats": {
                "active_courses": active_courses,
                "completed_courses": completed_courses,
                "total_learning_minutes": total_learning_minutes,
                "current_streak_days": current_streak,
                "lessons_completed": lessons_completed,
                "average_quiz_score": avg_quiz_score,
            },
            "continue_learning": continue_course,
            "todays_plan": {
                "estimated_minutes": sum(t.estimated_minutes for t in today_tasks),
                "tasks": [
                    {
                        "id": t.id,
                        "title": t.title,
                        "task_type": t.task_type,
                        "course_id": t.course_id,
                        "lesson_id": t.lesson_id,
                        "estimated_minutes": t.estimated_minutes,
                        "status": t.status,
                    }
                    for t in today_tasks
                ],
            },
            "upcoming_reviews": {
                "pending_count": due_total,
                "concepts": [
                    {"id": c.id, "front_prompt": c.front_prompt}
                    for c in due_cards[:4]
                ],
            },
            "recent_activity": recent_activity[:6],
        },
        message="Dashboard overview loaded",
    )
