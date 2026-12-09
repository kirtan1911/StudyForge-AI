from datetime import date, timedelta
from typing import List, Literal, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.auth import User
from app.models.course import Course, Lesson
from app.models.learning import LearningProgress, ReviewCard, StudyPlan, StudyTask
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/planner", tags=["Study Planner"])

DAY_CODES = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class GeneratePlanRequest(BaseModel):
    course_id: Optional[str] = None
    title: str = Field(default="Personalized Study Plan", min_length=2, max_length=200)
    daily_minutes: Literal[30, 60, 90, 120] = 60
    learning_goal: str = Field(default="Complete scheduled lessons steadily", max_length=255)
    target_deadline: Optional[date] = None
    preferred_days: List[Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]] = Field(
        default_factory=lambda: ["mon", "tue", "wed", "thu", "fri"]
    )
    confirm_overwrite: bool = False


class UpdateTaskRequest(BaseModel):
    status: Optional[Literal["pending", "completed", "skipped"]] = None
    scheduled_date: Optional[date] = None
    estimated_minutes: Optional[int] = Field(default=None, ge=5, le=240)


def _next_study_days(start: date, preferred: List[str], count_days_needed: int = 90) -> List[date]:
    pref_set = set(preferred or DAY_CODES)
    days = []
    cur = start
    while len(days) < count_days_needed:
        code = DAY_CODES[cur.weekday()]
        if code in pref_set:
            days.append(cur)
        cur += timedelta(days=1)
        if (cur - start).days > 365:
            break
    return days or [start]


@router.get("")
def get_planner_overview(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    plans = (
        db.query(StudyPlan)
        .filter(StudyPlan.user_id == user.id, StudyPlan.deleted_at.is_(None), StudyPlan.is_active.is_(True))
        .order_by(StudyPlan.created_at.desc())
        .all()
    )
    tasks = (
        db.query(StudyTask)
        .filter(StudyTask.user_id == user.id)
        .order_by(StudyTask.scheduled_date.asc(), StudyTask.created_at.asc())
        .all()
    )
    course_titles = {
        c.id: c.title
        for c in db.query(Course).filter(Course.owner_id == user.id, Course.deleted_at.is_(None)).all()
    }

    return api_success(
        data={
            "plans": [
                {
                    "id": p.id,
                    "course_id": p.course_id,
                    "course_title": course_titles.get(p.course_id, "All Courses") if p.course_id else "All Courses",
                    "title": p.title,
                    "daily_minutes": p.daily_minutes,
                    "learning_goal": p.learning_goal,
                    "target_deadline": p.target_deadline.isoformat() if p.target_deadline else None,
                    "preferred_days": p.preferred_days_json,
                    "estimated_completion_date": (
                        p.estimated_completion_date.isoformat() if p.estimated_completion_date else None
                    ),
                }
                for p in plans
            ],
            "tasks": [
                {
                    "id": t.id,
                    "study_plan_id": t.study_plan_id,
                    "course_id": t.course_id,
                    "course_title": course_titles.get(t.course_id, "") if t.course_id else "",
                    "lesson_id": t.lesson_id,
                    "task_type": t.task_type,
                    "title": t.title,
                    "scheduled_date": t.scheduled_date.isoformat(),
                    "estimated_minutes": t.estimated_minutes,
                    "status": t.status,
                }
                for t in tasks
            ],
        },
        message="Study planner loaded",
    )


@router.post("/generate")
def generate_study_plan(
    payload: GeneratePlanRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not payload.preferred_days:
        raise ValidationAppError("Select at least one preferred study day.")

    existing_active = (
        db.query(StudyPlan)
        .filter(
            StudyPlan.user_id == user.id,
            StudyPlan.deleted_at.is_(None),
            StudyPlan.is_active.is_(True),
        )
        .all()
    )
    if existing_active and not payload.confirm_overwrite:
        raise ConflictError(
            "You already have an active study plan. Confirm overwrite before replacing it."
        )

    # Collect pending lessons
    courses_q = db.query(Course).filter(Course.owner_id == user.id, Course.deleted_at.is_(None))
    if payload.course_id:
        courses_q = courses_q.filter(Course.id == payload.course_id)
    target_courses = courses_q.all()
    if not target_courses:
        raise ValidationAppError("Create or join at least one course before generating a study plan.")

    course_ids = [c.id for c in target_courses]
    completed_lesson_ids = {
        p.lesson_id
        for p in db.query(LearningProgress)
        .filter(
            LearningProgress.user_id == user.id,
            LearningProgress.status.in_(["completed", "skipped_by_placement"]),
        )
        .all()
    }
    lessons = (
        db.query(Lesson)
        .filter(Lesson.course_id.in_(course_ids))
        .order_by(Lesson.order_index.asc())
        .all()
    )
    pending_lessons = [l for l in lessons if l.id not in completed_lesson_ids]

    due_reviews = (
        db.query(ReviewCard)
        .filter(ReviewCard.user_id == user.id, ReviewCard.course_id.in_(course_ids))
        .count()
    )

    if existing_active:
        for old_plan in existing_active:
            old_plan.is_active = False
            db.query(StudyTask).filter(
                StudyTask.study_plan_id == old_plan.id, StudyTask.status == "pending"
            ).delete()

    plan = StudyPlan(
        user_id=user.id,
        course_id=payload.course_id,
        title=payload.title.strip(),
        daily_minutes=payload.daily_minutes,
        learning_goal=payload.learning_goal.strip(),
        target_deadline=payload.target_deadline,
        preferred_days_json=payload.preferred_days,
        is_active=True,
    )
    db.add(plan)
    db.flush()

    study_days = _next_study_days(date.today(), payload.preferred_days, max(30, len(pending_lessons) + 5))
    day_idx = 0
    day_minutes_used = 0
    last_date = study_days[0]

    for lesson in pending_lessons:
        dur = max(10, lesson.estimated_minutes)
        if day_minutes_used + dur > payload.daily_minutes and day_minutes_used > 0:
            day_idx = min(len(study_days) - 1, day_idx + 1)
            day_minutes_used = 0
        sched_date = study_days[day_idx]
        last_date = sched_date
        day_minutes_used += dur

        db.add(
            StudyTask(
                study_plan_id=plan.id,
                user_id=user.id,
                course_id=lesson.course_id,
                lesson_id=lesson.id,
                task_type="lesson",
                title=f"Study: {lesson.title}",
                scheduled_date=sched_date,
                estimated_minutes=dur,
                status="pending",
            )
        )
        db.add(
            StudyTask(
                study_plan_id=plan.id,
                user_id=user.id,
                course_id=lesson.course_id,
                lesson_id=lesson.id,
                task_type="quiz",
                title=f"Quiz: {lesson.title}",
                scheduled_date=sched_date,
                estimated_minutes=10,
                status="pending",
            )
        )

    if due_reviews > 0:
        db.add(
            StudyTask(
                study_plan_id=plan.id,
                user_id=user.id,
                course_id=payload.course_id,
                task_type="review",
                title=f"Spaced Repetition Review ({min(15, due_reviews)} cards)",
                scheduled_date=study_days[0],
                estimated_minutes=15,
                status="pending",
            )
        )

    plan.estimated_completion_date = last_date
    db.commit()
    return api_success(
        data={
            "plan_id": plan.id,
            "scheduled_lessons": len(pending_lessons),
            "estimated_completion_date": last_date.isoformat(),
        },
        message="Personalized study plan generated",
        status_code=201,
    )


@router.patch("/tasks/{task_id}")
def update_task(
    task_id: str,
    payload: UpdateTaskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    task = db.query(StudyTask).filter(StudyTask.id == task_id).first()
    if not task:
        raise NotFoundError("Study task not found.")
    if task.user_id != user.id:
        raise ForbiddenError("Access denied.")

    if payload.status is not None:
        task.status = payload.status
        task.completed_at = utc_now() if payload.status == "completed" else None
    if payload.scheduled_date is not None:
        task.scheduled_date = payload.scheduled_date
    if payload.estimated_minutes is not None:
        task.estimated_minutes = payload.estimated_minutes

    db.commit()
    return api_success(
        data={
            "id": task.id,
            "status": task.status,
            "scheduled_date": task.scheduled_date.isoformat(),
            "estimated_minutes": task.estimated_minutes,
        },
        message="Study task updated",
    )
