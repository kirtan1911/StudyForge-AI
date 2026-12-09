import re
import secrets
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session
from app.ai.rag import index_course_chunks
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.responses import api_success
from app.models.assessment import PlacementQuestion, PlacementTest, Quiz, QuizQuestion
from app.models.auth import User
from app.models.community_ai import CommunityCourse, CommunityEnrollment, CommunityReport
from app.models.course import (
    Concept,
    Course,
    CourseModule,
    CourseSource,
    Lesson,
    LessonConcept,
    LessonContent,
)
from app.modules.auth.deps import get_current_user, get_optional_user

router = APIRouter(prefix="/community", tags=["Community"])


class PublishCourseRequest(BaseModel):
    category: str = Field(default="Programming & AI", max_length=64)
    tags: List[str] = Field(default_factory=list, max_length=8)


class ReportCourseRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=120)
    details: str = Field(default="", max_length=1000)


@router.get("/courses")
def browse_community_courses(
    q: Optional[str] = Query(default=None, max_length=120),
    category: Optional[str] = Query(default=None, max_length=64),
    user: Optional[User] = Depends(get_optional_user),
    db: Session = Depends(get_db),
):
    query = (
        db.query(CommunityCourse, Course, User)
        .join(Course, CommunityCourse.course_id == Course.id)
        .join(User, CommunityCourse.publisher_id == User.id)
        .filter(Course.visibility == "public", Course.deleted_at.is_(None), Course.status == "ready")
    )
    if category and category != "All":
        query = query.filter(CommunityCourse.category == category)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(or_(Course.title.ilike(like), Course.description.ilike(like)))

    rows = query.order_by(CommunityCourse.learner_count.desc(), CommunityCourse.published_at.desc()).limit(40).all()

    enrolled_map = {}
    if user:
        for enr in db.query(CommunityEnrollment).filter(CommunityEnrollment.user_id == user.id).all():
            enrolled_map[enr.community_course_id] = enr

    items = []
    for cc, c, pub in rows:
        lesson_count = db.query(Lesson).filter(Lesson.course_id == c.id).count()
        enr = enrolled_map.get(cc.id)
        items.append(
            {
                "id": cc.id,
                "course_id": c.id,
                "title": c.title,
                "slug": c.slug,
                "description": c.description,
                "difficulty": c.difficulty,
                "category": cc.category,
                "tags": cc.tags_json,
                "thumbnail_url": c.thumbnail_url,
                "estimated_total_minutes": c.estimated_total_minutes,
                "lesson_count": lesson_count,
                "publisher_name": pub.full_name,
                "learner_count": cc.learner_count,
                "save_count": cc.save_count,
                "joined_course_id": enr.cloned_course_id if enr else None,
                "is_saved": bool(enr.is_saved) if enr else False,
                "published_at": cc.published_at.isoformat(),
            }
        )

    return api_success(data=items, message="Community courses loaded")


@router.get("/courses/{community_id}/preview")
def preview_community_course(community_id: str, db: Session = Depends(get_db)):
    cc = db.query(CommunityCourse).filter(CommunityCourse.id == community_id).first()
    if not cc:
        raise NotFoundError("Community course not found.")
    course = db.query(Course).filter(
        Course.id == cc.course_id, Course.visibility == "public", Course.deleted_at.is_(None)
    ).first()
    if not course:
        raise NotFoundError("Course is no longer public.")

    modules = (
        db.query(CourseModule)
        .filter(CourseModule.course_id == course.id)
        .order_by(CourseModule.order_index)
        .all()
    )
    syllabus = []
    for m in modules:
        lessons = (
            db.query(Lesson)
            .filter(Lesson.module_id == m.id)
            .order_by(Lesson.order_index)
            .all()
        )
        syllabus.append(
            {
                "title": m.title,
                "description": m.description,
                "lessons": [
                    {"title": l.title, "summary": l.summary, "estimated_minutes": l.estimated_minutes}
                    for l in lessons
                ],
            }
        )
    return api_success(
        data={
            "id": cc.id,
            "title": course.title,
            "description": course.description,
            "difficulty": course.difficulty,
            "category": cc.category,
            "estimated_total_minutes": course.estimated_total_minutes,
            "learner_count": cc.learner_count,
            "modules": syllabus,
        },
        message="Community course preview",
    )


@router.post("/publish/{course_id}")
def publish_course(
    course_id: str,
    payload: PublishCourseRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Only the course owner can publish this course.")
    if course.status != "ready":
        raise ConflictError("Wait until course generation completes before publishing.")

    course.visibility = "public"
    course.category = payload.category.strip()
    cc = db.query(CommunityCourse).filter(CommunityCourse.course_id == course.id).first()
    if not cc:
        cc = CommunityCourse(
            course_id=course.id,
            publisher_id=user.id,
            category=payload.category.strip(),
            tags_json=payload.tags,
        )
        db.add(cc)
    else:
        cc.category = payload.category.strip()
        cc.tags_json = payload.tags
    db.commit()
    db.refresh(cc)
    return api_success(data={"community_id": cc.id, "visibility": "public"}, message="Course published to community")


@router.post("/unpublish/{course_id}")
def unpublish_course(
    course_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = db.query(Course).filter(Course.id == course_id, Course.deleted_at.is_(None)).first()
    if not course or course.owner_id != user.id:
        raise ForbiddenError("Access denied.")
    course.visibility = "private"
    db.commit()
    return api_success(data={"visibility": "private"}, message="Course is now private")


@router.post("/courses/{community_id}/join")
def join_community_course(
    community_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cc = db.query(CommunityCourse).filter(CommunityCourse.id == community_id).first()
    if not cc:
        raise NotFoundError("Community course not found.")
    src_course = db.query(Course).filter(
        Course.id == cc.course_id, Course.visibility == "public", Course.deleted_at.is_(None)
    ).first()
    if not src_course:
        raise NotFoundError("Public course not available.")

    existing = (
        db.query(CommunityEnrollment)
        .filter(CommunityEnrollment.community_course_id == cc.id, CommunityEnrollment.user_id == user.id)
        .first()
    )
    if existing and existing.cloned_course_id:
        return api_success(data={"course_id": existing.cloned_course_id}, message="Already enrolled in course")

    # Clone structured syllabus without exposing private raw upload payloads
    slug_base = re.sub(r"[^a-z0-9]+", "-", src_course.title.lower()).strip("-")[:55] or "course"
    cloned = Course(
        owner_id=user.id,
        title=src_course.title,
        slug=f"{slug_base}-{secrets.token_hex(3)}",
        description=src_course.description,
        difficulty=src_course.difficulty,
        language=src_course.language,
        learning_goal=src_course.learning_goal,
        preferred_style=src_course.preferred_style,
        category=src_course.category,
        thumbnail_url=src_course.thumbnail_url,
        estimated_total_minutes=src_course.estimated_total_minutes,
        visibility="private",
        status="ready",
    )
    db.add(cloned)
    db.flush()

    orig_src = db.query(CourseSource).filter(CourseSource.course_id == src_course.id).first()
    if orig_src:
        db.add(
            CourseSource(
                course_id=cloned.id,
                source_type=orig_src.source_type,
                source_url=orig_src.source_url if orig_src.source_type != "pdf" else None,
                external_id=orig_src.external_id,
                title=orig_src.title,
                author_or_channel=orig_src.author_or_channel,
                duration_seconds=orig_src.duration_seconds,
                raw_text="",
                transcript_segments=[],
                metadata_json={"joined_from_community": True},
            )
        )

    concept_remap = {}
    for c in db.query(Concept).filter(Concept.course_id == src_course.id).all():
        nc = Concept(
            course_id=cloned.id,
            name=c.name,
            slug=c.slug,
            definition=c.definition,
            importance_level=c.importance_level,
        )
        db.add(nc)
        db.flush()
        concept_remap[c.id] = nc.id

    for mod in db.query(CourseModule).filter(CourseModule.course_id == src_course.id).order_by(CourseModule.order_index).all():
        nmod = CourseModule(
            course_id=cloned.id,
            order_index=mod.order_index,
            title=mod.title,
            description=mod.description,
            estimated_minutes=mod.estimated_minutes,
        )
        db.add(nmod)
        db.flush()
        for l in db.query(Lesson).filter(Lesson.module_id == mod.id).order_by(Lesson.order_index).all():
            nl = Lesson(
                course_id=cloned.id,
                module_id=nmod.id,
                order_index=l.order_index,
                title=l.title,
                summary=l.summary,
                estimated_minutes=l.estimated_minutes,
                source_start_sec=l.source_start_sec,
                source_end_sec=l.source_end_sec,
                source_reference=l.source_reference,
            )
            db.add(nl)
            db.flush()
            lc_orig = db.query(LessonContent).filter(LessonContent.lesson_id == l.id).first()
            if lc_orig:
                db.add(
                    LessonContent(
                        lesson_id=nl.id,
                        learning_objectives=lc_orig.learning_objectives,
                        simple_explanation=lc_orig.simple_explanation,
                        detailed_explanation=lc_orig.detailed_explanation,
                        examples=lc_orig.examples,
                        key_takeaways=lc_orig.key_takeaways,
                        related_lesson_ids=[],
                    )
                )
            for lcon in db.query(LessonConcept).filter(LessonConcept.lesson_id == l.id).all():
                if lcon.concept_id in concept_remap:
                    db.add(LessonConcept(lesson_id=nl.id, concept_id=concept_remap[lcon.concept_id]))

            orig_quiz = db.query(Quiz).filter(Quiz.lesson_id == l.id).first()
            if orig_quiz:
                nq = Quiz(
                    lesson_id=nl.id,
                    title=orig_quiz.title,
                    difficulty=orig_quiz.difficulty,
                    pass_percent=orig_quiz.pass_percent,
                )
                db.add(nq)
                db.flush()
                for qq in db.query(QuizQuestion).filter(QuizQuestion.quiz_id == orig_quiz.id).all():
                    db.add(
                        QuizQuestion(
                            quiz_id=nq.id,
                            concept_id=concept_remap.get(qq.concept_id) if qq.concept_id else None,
                            order_index=qq.order_index,
                            question_type=qq.question_type,
                            prompt=qq.prompt,
                            options_json=qq.options_json,
                            correct_answer=qq.correct_answer,
                            rubric=qq.rubric,
                            explanation=qq.explanation,
                            source_timestamp_sec=qq.source_timestamp_sec,
                        )
                    )

    orig_pt = db.query(PlacementTest).filter(PlacementTest.course_id == src_course.id).first()
    if orig_pt:
        npt = PlacementTest(
            course_id=cloned.id,
            title=orig_pt.title,
            instructions=orig_pt.instructions,
            total_questions=orig_pt.total_questions,
        )
        db.add(npt)
        db.flush()
        for pq in db.query(PlacementQuestion).filter(PlacementQuestion.placement_test_id == orig_pt.id).all():
            db.add(
                PlacementQuestion(
                    placement_test_id=npt.id,
                    concept_id=concept_remap.get(pq.concept_id) if pq.concept_id else None,
                    order_index=pq.order_index,
                    question_text=pq.question_text,
                    options_json=pq.options_json,
                    correct_option_index=pq.correct_option_index,
                    explanation=pq.explanation,
                )
            )

    if not existing:
        db.add(
            CommunityEnrollment(
                community_course_id=cc.id,
                user_id=user.id,
                cloned_course_id=cloned.id,
            )
        )
    else:
        existing.cloned_course_id = cloned.id
    cc.learner_count += 1
    db.commit()
    index_course_chunks(db, cloned)
    return api_success(data={"course_id": cloned.id}, message="Joined community course", status_code=201)


@router.post("/courses/{community_id}/save")
def toggle_save_community_course(
    community_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cc = db.query(CommunityCourse).filter(CommunityCourse.id == community_id).first()
    if not cc:
        raise NotFoundError("Community course not found.")
    enr = (
        db.query(CommunityEnrollment)
        .filter(CommunityEnrollment.community_course_id == cc.id, CommunityEnrollment.user_id == user.id)
        .first()
    )
    if not enr:
        enr = CommunityEnrollment(community_course_id=cc.id, user_id=user.id, is_saved=True)
        db.add(enr)
        cc.save_count += 1
    else:
        enr.is_saved = not enr.is_saved
        cc.save_count = max(0, cc.save_count + (1 if enr.is_saved else -1))
    db.commit()
    return api_success(data={"is_saved": enr.is_saved, "save_count": cc.save_count}, message="Saved state updated")


@router.post("/courses/{community_id}/report")
def report_community_course(
    community_id: str,
    payload: ReportCourseRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    cc = db.query(CommunityCourse).filter(CommunityCourse.id == community_id).first()
    if not cc:
        raise NotFoundError("Community course not found.")
    db.add(
        CommunityReport(
            community_course_id=cc.id,
            reporter_id=user.id,
            reason=payload.reason.strip(),
            details=payload.details.strip(),
        )
    )
    db.commit()
    return api_success(data=None, message="Report submitted for review", status_code=201)
