from datetime import datetime
from typing import Optional
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base
from app.models.mixins import SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin


class VideoClipProject(Base, UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "video_clip_projects"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    course_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("courses.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(
        String(40), index=True
    )  # youtube_video | uploaded_video
    source_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    external_video_id: Mapped[Optional[str]] = mapped_column(String(120), nullable=True, index=True)
    thumbnail_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    author_or_channel: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    source_file_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    source_file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    source_mime_type: Mapped[Optional[str]] = mapped_column(String(120), nullable=True)

    total_duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    segmentation_mode: Mapped[str] = mapped_column(
        String(30), default="fixed"
    )  # fixed | ai_topic
    segment_duration_minutes: Mapped[int] = mapped_column(Integer, default=20)

    download_authorized: Mapped[bool] = mapped_column(Boolean, default=False)
    export_blocked_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    transcript_segments: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    metadata_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)

    segments = relationship(
        "VideoClipSegment",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="VideoClipSegment.order_index",
    )
    export_jobs = relationship(
        "VideoClipExportJob",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="VideoClipExportJob.created_at.desc()",
    )


class VideoClipSegment(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "video_clip_segments"

    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_clip_projects.id", ondelete="CASCADE"), index=True
    )
    order_index: Mapped[int] = mapped_column(Integer, index=True)
    title: Mapped[str] = mapped_column(String(255))
    topic_summary: Mapped[str] = mapped_column(Text, default="")
    start_sec: Mapped[int] = mapped_column(Integer)
    end_sec: Mapped[int] = mapped_column(Integer)
    duration_sec: Mapped[int] = mapped_column(Integer)
    segmentation_mode: Mapped[str] = mapped_column(String(30), default="fixed")
    key_concepts: Mapped[list] = mapped_column(JSON, default=list)

    project = relationship("VideoClipProject", back_populates="segments")
    export_jobs = relationship("VideoClipExportJob", back_populates="segment")


class VideoClipExportJob(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "video_clip_export_jobs"

    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("video_clip_projects.id", ondelete="CASCADE"), index=True
    )
    segment_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("video_clip_segments.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(255))
    start_sec: Mapped[int] = mapped_column(Integer)
    end_sec: Mapped[int] = mapped_column(Integer)
    duration_sec: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(
        String(30), default="queued", index=True
    )  # queued | processing | completed | failed | expired
    progress_percent: Mapped[int] = mapped_column(Integer, default=0)
    output_file_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    output_file_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    output_file_size_bytes: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    cleaned_up_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    project = relationship("VideoClipProject", back_populates="export_jobs")
    segment = relationship("VideoClipSegment", back_populates="export_jobs")
