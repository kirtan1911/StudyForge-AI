from datetime import datetime
from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from app.models.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin, _utcnow


class Course(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "courses"

    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    slug: Mapped[str] = mapped_column(String(240), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    difficulty: Mapped[str] = mapped_column(String(32), default="beginner", nullable=False)
    language: Mapped[str] = mapped_column(String(48), default="English", nullable=False)
    learning_goal: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    preferred_style: Mapped[str] = mapped_column(String(64), default="balanced", nullable=False)
    category: Mapped[str] = mapped_column(String(64), default="General", index=True, nullable=False)
    thumbnail_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    estimated_total_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    visibility: Mapped[str] = mapped_column(String(24), default="private", index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True, nullable=False)

    sources = relationship("CourseSource", back_populates="course", cascade="all, delete-orphan")
    modules = relationship(
        "CourseModule",
        back_populates="course",
        order_by="CourseModule.order_index",
        cascade="all, delete-orphan",
    )
    concepts = relationship("Concept", back_populates="course", cascade="all, delete-orphan")


class CourseSource(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "course_sources"

    course_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    author_or_channel: Mapped[str | None] = mapped_column(String(160), nullable=True)
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="", nullable=False)
    transcript_segments: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)

    course = relationship("Course", back_populates="sources")


class CourseModule(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "course_modules"

    course_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=15, nullable=False)

    course = relationship("Course", back_populates="modules")
    lessons = relationship(
        "Lesson",
        back_populates="module",
        order_by="Lesson.order_index",
        cascade="all, delete-orphan",
    )


class Lesson(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "lessons"

    course_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    module_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("course_modules.id", ondelete="CASCADE"), index=True, nullable=False
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(220), nullable=False)
    summary: Mapped[str] = mapped_column(Text, default="", nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=12, nullable=False)
    source_start_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_end_sec: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source_reference: Mapped[str | None] = mapped_column(String(512), nullable=True)

    module = relationship("CourseModule", back_populates="lessons")
    content = relationship(
        "LessonContent", back_populates="lesson", uselist=False, cascade="all, delete-orphan"
    )
    lesson_concepts = relationship("LessonConcept", back_populates="lesson", cascade="all, delete-orphan")


class LessonContent(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "lesson_content"

    lesson_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lessons.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    learning_objectives: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    simple_explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    detailed_explanation: Mapped[str] = mapped_column(Text, default="", nullable=False)
    examples: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    key_takeaways: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    related_lesson_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    lesson = relationship("Lesson", back_populates="content")


class Concept(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "concepts"

    course_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("courses.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), index=True, nullable=False)
    definition: Mapped[str] = mapped_column(Text, default="", nullable=False)
    importance_level: Mapped[str] = mapped_column(String(24), default="core", nullable=False)

    course = relationship("Course", back_populates="concepts")


class LessonConcept(Base, UUIDPrimaryKeyMixin):
    __tablename__ = "lesson_concepts"
    __table_args__ = (UniqueConstraint("lesson_id", "concept_id", name="uq_lesson_concept"),)

    lesson_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("lessons.id", ondelete="CASCADE"), index=True, nullable=False
    )
    concept_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("concepts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)

    lesson = relationship("Lesson", back_populates="lesson_concepts")
    concept = relationship("Concept")


class GenerationJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "generation_jobs"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    course_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("courses.id", ondelete="SET NULL"), index=True, nullable=True
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="queued", index=True, nullable=False)
    current_step: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_step_label: Mapped[str] = mapped_column(String(120), default="Queued", nullable=False)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    config_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    checkpoint_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
