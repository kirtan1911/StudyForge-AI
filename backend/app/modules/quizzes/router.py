from typing import Dict
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.ai.providers import AIService
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.assessment import Quiz, QuizAnswer, QuizAttempt, QuizQuestion
from app.models.auth import User
from app.models.course import Concept, Course, Lesson
from app.models.learning import StudySession
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/quizzes", tags=["Quizzes"])


class SubmitQuizRequest(BaseModel):
    answers: Dict[str, str]
    duration_seconds: int = Field(default=60, ge=0, le=7200)


@router.get("/lesson/{lesson_id}")
def get_lesson_quiz(
    lesson_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    lesson = db.query(Lesson).filter(Lesson.id == lesson_id).first()
    if not lesson:
        raise NotFoundError("Lesson not found.")
    course = db.query(Course).filter(Course.id == lesson.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Access denied.")

    quiz = db.query(Quiz).filter(Quiz.lesson_id == lesson.id).first()
    if not quiz:
        raise NotFoundError("Quiz not found for this lesson.")

    questions = (
        db.query(QuizQuestion)
        .filter(QuizQuestion.quiz_id == quiz.id)
        .order_by(QuizQuestion.order_index)
        .all()
    )
    attempts = (
        db.query(QuizAttempt)
        .filter(QuizAttempt.quiz_id == quiz.id, QuizAttempt.user_id == user.id)
        .order_by(QuizAttempt.submitted_at.desc())
        .limit(10)
        .all()
    )

    return api_success(
        data={
            "id": quiz.id,
            "lesson_id": lesson.id,
            "lesson_title": lesson.title,
            "course_id": course.id,
            "title": quiz.title,
            "difficulty": quiz.difficulty,
            "time_limit_seconds": quiz.time_limit_seconds,
            "pass_percent": quiz.pass_percent,
            # Never expose correct_answer before submission
            "questions": [
                {
                    "id": q.id,
                    "order_index": q.order_index,
                    "question_type": q.question_type,
                    "prompt": q.prompt,
                    "options": q.options_json,
                }
                for q in questions
            ],
            "attempts": [
                {
                    "id": a.id,
                    "score_percent": a.score_percent,
                    "correct_count": a.correct_count,
                    "total_questions": a.total_questions,
                    "weak_topics": a.weak_topics,
                    "submitted_at": a.submitted_at.isoformat(),
                }
                for a in attempts
            ],
        },
        message="Quiz loaded",
    )


@router.post("/{quiz_id}/submit")
async def submit_quiz(
    quiz_id: str,
    payload: SubmitQuizRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    quiz = db.query(Quiz).filter(Quiz.id == quiz_id).first()
    if not quiz:
        raise NotFoundError("Quiz not found.")
    lesson = db.query(Lesson).filter(Lesson.id == quiz.lesson_id).first()
    course = db.query(Course).filter(Course.id == lesson.course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Access denied.")

    questions = (
        db.query(QuizQuestion)
        .filter(QuizQuestion.quiz_id == quiz.id)
        .order_by(QuizQuestion.order_index)
        .all()
    )
    ai = AIService()

    total_score = 0.0
    correct_count = 0
    weak_topics = []
    graded_items = []

    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=user.id,
        score_percent=0.0,
        correct_count=0,
        total_questions=len(questions),
        weak_topics=[],
        duration_seconds=payload.duration_seconds,
    )
    db.add(attempt)
    db.flush()

    for q in questions:
        user_ans = (payload.answers.get(q.id) or "").strip()
        if q.question_type in {"mcq", "true_false"}:
            is_right = user_ans.lower() == q.correct_answer.strip().lower()
            ratio = 1.0 if is_right else 0.0
            feedback = q.explanation
        else:
            eval_res = await ai.evaluate_subjective_answer(
                question_prompt=q.prompt,
                expected_answer=q.correct_answer,
                rubric=q.rubric or q.explanation,
                user_answer=user_ans,
                db=db,
                user_id=user.id,
                course_id=course.id,
            )
            ratio = float(eval_res["score_ratio"])
            is_right = bool(eval_res["is_correct"])
            feedback = str(eval_res["feedback"])

        total_score += ratio
        if is_right:
            correct_count += 1
        elif q.concept_id:
            concept = db.query(Concept).filter(Concept.id == q.concept_id).first()
            if concept and concept.name not in weak_topics:
                weak_topics.append(concept.name)

        db.add(
            QuizAnswer(
                attempt_id=attempt.id,
                question_id=q.id,
                user_answer=user_ans,
                is_correct=is_right,
                score_ratio=ratio,
                ai_feedback=feedback,
            )
        )
        graded_items.append(
            {
                "question_id": q.id,
                "prompt": q.prompt,
                "question_type": q.question_type,
                "user_answer": user_ans,
                "correct_answer": q.correct_answer,
                "is_correct": is_right,
                "score_ratio": ratio,
                "explanation": q.explanation,
                "feedback": feedback,
                "source_timestamp_sec": q.source_timestamp_sec,
            }
        )

    attempt.score_percent = round((total_score / max(1, len(questions))) * 100, 1)
    attempt.correct_count = correct_count
    attempt.weak_topics = weak_topics

    if payload.duration_seconds > 0:
        db.add(
            StudySession(
                user_id=user.id,
                course_id=course.id,
                lesson_id=lesson.id,
                duration_seconds=payload.duration_seconds,
                activity_type="quiz",
                ended_at=utc_now(),
            )
        )

    db.commit()
    return api_success(
        data={
            "attempt_id": attempt.id,
            "score_percent": attempt.score_percent,
            "passed": attempt.score_percent >= quiz.pass_percent,
            "correct_count": correct_count,
            "total_questions": len(questions),
            "weak_topics": weak_topics,
            "results": graded_items,
        },
        message="Quiz evaluated",
    )
