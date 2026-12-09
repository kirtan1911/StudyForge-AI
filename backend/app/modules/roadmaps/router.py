import re
import secrets
from typing import List, Optional
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, NotFoundError
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.auth import User
from app.models.community_ai import Roadmap, RoadmapCourse
from app.modules.auth.deps import get_current_user

router = APIRouter(prefix="/roadmaps", tags=["Roadmaps"])

CURATED_ROADMAPS = [
    {
        "title": "Applied AI Engineer Roadmap",
        "description": "Structured multi-stage path from Python fundamentals to production Generative AI systems.",
        "stages": [
            ("Python Basics", "Syntax, functions, data types, virtual environments", 8),
            ("Data Structures & Algorithms", "Complexity, trees, graphs, hash maps", 10),
            ("SQL and Databases", "Relational modeling, indexing, transactions", 6),
            ("Statistics & Probability", "Distributions, hypothesis testing, Bayes", 8),
            ("Machine Learning", "Regression, classification, evaluation metrics", 12),
            ("Deep Learning", "Neural networks, backprop, PyTorch", 14),
            ("Generative AI & RAG", "Transformers, embeddings, retrieval, agents", 12),
        ],
    },
    {
        "title": "Modern Full-Stack Web Developer",
        "description": "End-to-end engineering path covering TypeScript, React, Next.js, FastAPI, and cloud deployment.",
        "stages": [
            ("HTML, CSS & JavaScript", "Semantic markup, layout systems, async JS", 8),
            ("TypeScript & React", "Components, hooks, state, strict typing", 10),
            ("Next.js App Router", "SSR, routing, forms, performance", 8),
            ("Python & FastAPI", "REST APIs, Pydantic, authentication", 10),
            ("PostgreSQL & Docker", "Migrations, indexing, containers", 8),
        ],
    },
]


class RoadmapStageInput(BaseModel):
    stage_title: str = Field(min_length=2, max_length=200)
    objectives: str = Field(default="", max_length=1000)
    course_id: Optional[str] = None
    estimated_hours: int = Field(default=4, ge=1, le=200)


class CreateRoadmapRequest(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)
    is_public: bool = False
    stages: List[RoadmapStageInput] = Field(min_length=1, max_length=20)


class ToggleStageRequest(BaseModel):
    is_completed: bool


def _slugify(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:60] or "roadmap"
    return f"{base}-{secrets.token_hex(3)}"


def _ensure_curated_roadmaps(db: Session, user_id: str) -> None:
    has_any = db.query(Roadmap).filter(Roadmap.user_id == user_id, Roadmap.deleted_at.is_(None)).count()
    if has_any > 0:
        return
    for item in CURATED_ROADMAPS:
        total_hrs = sum(s[2] for s in item["stages"])
        rm = Roadmap(
            user_id=user_id,
            title=item["title"],
            slug=_slugify(item["title"]),
            description=item["description"],
            is_public=False,
            is_curated=True,
            estimated_hours=total_hrs,
        )
        db.add(rm)
        db.flush()
        prev_id = None
        for idx, (st_title, obj, hrs) in enumerate(item["stages"], start=1):
            stage = RoadmapCourse(
                roadmap_id=rm.id,
                order_index=idx,
                stage_title=st_title,
                objectives=obj,
                prerequisite_stage_id=prev_id,
                estimated_hours=hrs,
            )
            db.add(stage)
            db.flush()
            prev_id = stage.id
    db.commit()


def _serialize_roadmap(rm: Roadmap) -> dict:
    stages = sorted(rm.stages, key=lambda s: s.order_index)
    completed = sum(1 for s in stages if s.is_completed)
    next_rec = next((s.stage_title for s in stages if not s.is_completed), None)
    return {
        "id": rm.id,
        "title": rm.title,
        "slug": rm.slug,
        "description": rm.description,
        "is_public": rm.is_public,
        "is_curated": rm.is_curated,
        "estimated_hours": rm.estimated_hours,
        "completed_stages": completed,
        "total_stages": len(stages),
        "progress_percent": int((completed / len(stages)) * 100) if stages else 0,
        "next_recommended_stage": next_rec,
        "stages": [
            {
                "id": s.id,
                "order_index": s.order_index,
                "stage_title": s.stage_title,
                "objectives": s.objectives,
                "course_id": s.course_id,
                "prerequisite_stage_id": s.prerequisite_stage_id,
                "estimated_hours": s.estimated_hours,
                "is_completed": s.is_completed,
            }
            for s in stages
        ],
    }


@router.get("")
def list_roadmaps(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    _ensure_curated_roadmaps(db, user.id)
    rms = (
        db.query(Roadmap)
        .filter(Roadmap.user_id == user.id, Roadmap.deleted_at.is_(None))
        .order_by(Roadmap.is_curated.asc(), Roadmap.created_at.desc())
        .all()
    )
    return api_success(data=[_serialize_roadmap(r) for r in rms], message="Roadmaps loaded")


@router.post("")
def create_roadmap(
    payload: CreateRoadmapRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    total_hrs = sum(s.estimated_hours for s in payload.stages)
    rm = Roadmap(
        user_id=user.id,
        title=payload.title.strip(),
        slug=_slugify(payload.title),
        description=payload.description.strip(),
        is_public=payload.is_public,
        is_curated=False,
        estimated_hours=total_hrs,
    )
    db.add(rm)
    db.flush()

    prev_id = None
    for idx, st in enumerate(payload.stages, start=1):
        stage = RoadmapCourse(
            roadmap_id=rm.id,
            course_id=st.course_id,
            order_index=idx,
            stage_title=st.stage_title.strip(),
            objectives=st.objectives.strip(),
            prerequisite_stage_id=prev_id,
            estimated_hours=st.estimated_hours,
        )
        db.add(stage)
        db.flush()
        prev_id = stage.id

    db.commit()
    db.refresh(rm)
    return api_success(data=_serialize_roadmap(rm), message="Custom roadmap created", status_code=201)


@router.patch("/stages/{stage_id}")
def toggle_stage(
    stage_id: str,
    payload: ToggleStageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stage = db.query(RoadmapCourse).filter(RoadmapCourse.id == stage_id).first()
    if not stage:
        raise NotFoundError("Roadmap stage not found.")
    rm = db.query(Roadmap).filter(Roadmap.id == stage.roadmap_id, Roadmap.deleted_at.is_(None)).first()
    if not rm or rm.user_id != user.id:
        raise ForbiddenError("Access denied.")
    stage.is_completed = payload.is_completed
    db.commit()
    return api_success(data={"id": stage.id, "is_completed": stage.is_completed}, message="Stage updated")


@router.delete("/{roadmap_id}")
def delete_roadmap(
    roadmap_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rm = db.query(Roadmap).filter(Roadmap.id == roadmap_id, Roadmap.deleted_at.is_(None)).first()
    if not rm or rm.user_id != user.id:
        raise NotFoundError("Roadmap not found.")
    rm.deleted_at = utc_now()
    db.commit()
    return api_success(data=None, message="Roadmap deleted")
