from typing import Dict
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.responses import api_success
from app.models.assessment import PlacementAttempt, PlacementQuestion, PlacementTest
from app.models.auth import User
from app.models.course import Concept, Course, Lesson, LessonConcept
from app.models.learning import LearningProgress
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/placement-tests", tags=["Placement Tests"])


class SubmitPlacementRequest(BaseModel):
    answers: Dict[str, int]  # question_id -> selected option index


@router.get("/course/{course_id}")
def get_course_placement_test(
    course_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id, Course.deleted_at.is_(None)).first()
    if not course:
        raise NotFoundError("Course not found.")
    if course.owner_id != user.id:
        raise ForbiddenError("Access denied.")

    pt = db.query(PlacementTest).filter(PlacementTest.course_id == course.id).first()
    if not pt:
        raise NotFoundError("No placement test found for this course.")

    questions = (
        db.query(PlacementQuestion)
        .filter(PlacementQuestion.placement_test_id == pt.id)
        .order_by(PlacementQuestion.order_index)
        .all()
    )
    latest = (
        db.query(PlacementAttempt)
        .filter(PlacementAttempt.placement_test_id == pt.id, PlacementAttempt.user_id == user.id)
        .order_by(PlacementAttempt.completed_at.desc())
        .first()
    )

    return api_success(
        data={
            "id": pt.id,
            "course_id": course.id,
            "title": pt.title,
            "instructions": pt.instructions,
            "questions": [
                {
                    "id": q.id,
                    "order_index": q.order_index,
                    "question_text": q.question_text,
                    "options": q.options_json,
                }
                for q in questions
            ],
            "latest_attempt": {
                "score_percent": latest.score_percent,
                "strong_concepts": latest.strong_concepts,
                "weak_concepts": latest.weak_concepts,
                "skipped_lesson_ids": latest.skipped_lesson_ids,
                "recommended_lesson_ids": latest.recommended_lesson_ids,
            }
            if latest
            else None,
        },
        message="Placement test loaded",
    )


@router.post("/{placement_test_id}/submit")
def submit_placement_test(
    placement_test_id: str,
    payload: SubmitPlacementRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pt = db.query(PlacementTest).filter(PlacementTest.id == placement_test_id).first()
    if not pt:
        raise NotFoundError("Placement test not found.")
    course = db.query(Course).filter(Course.id == pt.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Access denied.")

    questions = (
        db.query(PlacementQuestion)
        .filter(PlacementQuestion.placement_test_id == pt.id)
        .order_by(PlacementQuestion.order_index)
        .all()
    )
    strong_concepts = []
    weak_concepts = []
    strong_concept_ids = set()
    weak_concept_ids = set()
    correct = 0

    for q in questions:
        chosen = payload.answers.get(q.id, -1)
        is_right = chosen == q.correct_option_index
        if is_right:
            correct += 1
        concept = db.query(Concept).filter(Concept.id == q.concept_id).first() if q.concept_id else None
        c_name = concept.name if concept else f"Topic {q.order_index}"
        if is_right:
            strong_concepts.append(c_name)
            if concept:
                strong_concept_ids.add(concept.id)
        else:
            weak_concepts.append(c_name)
            if concept:
                weak_concept_ids.add(concept.id)

    score_pct = round((correct / max(1, len(questions))) * 100, 1)

    lessons = (
        db.query(Lesson)
        .filter(Lesson.course_id == course.id)
        .order_by(Lesson.order_index)
        .all()
    )
    skipped_ids = []
    recommended_ids = []
    saved_minutes = 0

    for lesson in lessons:
        l_cids = {
            lc.concept_id
            for lc in db.query(LessonConcept).filter(LessonConcept.lesson_id == lesson.id).all()
        }
        # Skip only if the lesson has mapped concepts, all mastered, and none weak
        if l_cids and (l_cids & strong_concept_ids) and not (l_cids & weak_concept_ids):
            skipped_ids.append(lesson.id)
            saved_minutes += lesson.estimated_minutes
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
            if prog.status == "not_started":
                prog.status = "skipped_by_placement"
                prog.progress_percent = 100
        else:
            recommended_ids.append(lesson.id)

    attempt = PlacementAttempt(
        placement_test_id=pt.id,
        user_id=user.id,
        score_percent=score_pct,
        strong_concepts=strong_concepts,
        weak_concepts=weak_concepts,
        skipped_lesson_ids=skipped_ids,
        recommended_lesson_ids=recommended_ids,
        answers_json=payload.answers,
    )
    db.add(attempt)
    db.commit()

    return api_success(
        data={
            "score_percent": score_pct,
            "strong_concepts": strong_concepts,
            "weak_concepts": weak_concepts,
            "skipped_lesson_ids": skipped_ids,
            "recommended_lesson_ids": recommended_ids,
            "saved_minutes": saved_minutes,
        },
        message="Placement diagnostic evaluated",
    )
