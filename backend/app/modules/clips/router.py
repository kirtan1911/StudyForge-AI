from pathlib import Path
from typing import Any, Dict, List, Literal, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, Header, Request, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.rate_limit import rate_limiter
from app.core.responses import api_success
from app.core.security import utc_now
from app.ingestion.youtube import inspect_youtube_source
from app.models.auth import User
from app.models.clips import VideoClipExportJob, VideoClipProject, VideoClipSegment
from app.models.course import Course, CourseModule, CourseSource, Lesson
from app.modules.auth.deps import get_current_user
from app.modules.clips.service import (
    YOUTUBE_EXPORT_BLOCK_REASON,
    _safe_unlink,
    cleanup_expired_exports,
    format_timestamp,
    generate_project_segments,
    run_export_job,
    validate_and_save_video_upload,
    validate_segment_timestamps,
)

router = APIRouter(prefix="/clips", tags=["Study Video Clips"])


class CreateYouTubeClipProjectRequest(BaseModel):
    url: str = Field(min_length=8, max_length=1024)
    segmentation_mode: Literal["fixed", "ai_topic"] = "fixed"
    segment_duration_minutes: int = Field(default=20, ge=1, le=240)
    duration_seconds_override: Optional[int] = Field(default=None, ge=60, le=86400)
    title: Optional[str] = Field(default=None, max_length=255)


class SegmentConfigRequest(BaseModel):
    segmentation_mode: Literal["fixed", "ai_topic"] = "fixed"
    segment_duration_minutes: int = Field(default=20, ge=1, le=240)


class CreateExportRequest(BaseModel):
    project_id: str = Field(min_length=1, max_length=64)
    segment_ids: List[str] = Field(default_factory=list, max_length=30)
    custom_title: Optional[str] = Field(default=None, max_length=200)
    start_sec: Optional[int] = Field(default=None, ge=0)
    end_sec: Optional[int] = Field(default=None, ge=1)


def _get_owned_project(db: Session, project_id: str, user_id: str) -> VideoClipProject:
    project = (
        db.query(VideoClipProject)
        .filter(
            VideoClipProject.id == project_id,
            VideoClipProject.deleted_at.is_(None),
        )
        .first()
    )
    if not project:
        raise NotFoundError("Study clip project not found.")
    if project.user_id != user_id:
        raise ForbiddenError("You do not have permission to access this study clip project.")
    return project


def _get_owned_export(db: Session, export_id: str, user_id: str) -> VideoClipExportJob:
    job = db.query(VideoClipExportJob).filter(VideoClipExportJob.id == export_id).first()
    if not job:
        raise NotFoundError("Clip export job not found.")
    if job.user_id != user_id:
        raise ForbiddenError("You do not have permission to access this export job.")
    return job


def _serialize_segment(seg: VideoClipSegment) -> Dict[str, Any]:
    return {
        "id": seg.id,
        "order_index": seg.order_index,
        "title": seg.title,
        "topic_summary": seg.topic_summary,
        "start_sec": seg.start_sec,
        "end_sec": seg.end_sec,
        "duration_sec": seg.duration_sec,
        "start_label": format_timestamp(seg.start_sec),
        "end_label": format_timestamp(seg.end_sec),
        "duration_label": format_timestamp(seg.duration_sec),
        "segmentation_mode": seg.segmentation_mode,
        "key_concepts": seg.key_concepts or [],
    }


def _serialize_export(job: VideoClipExportJob) -> Dict[str, Any]:
    return {
        "id": job.id,
        "project_id": job.project_id,
        "segment_id": job.segment_id,
        "title": job.title,
        "start_sec": job.start_sec,
        "end_sec": job.end_sec,
        "duration_sec": job.duration_sec,
        "start_label": format_timestamp(job.start_sec),
        "end_label": format_timestamp(job.end_sec),
        "status": job.status,
        "progress_percent": job.progress_percent,
        "output_file_name": job.output_file_name,
        "output_file_size_bytes": job.output_file_size_bytes,
        "error_message": job.error_message,
        "expires_at": job.expires_at.isoformat() if job.expires_at else None,
        "created_at": job.created_at.isoformat(),
    }


def _serialize_project(project: VideoClipProject, *, include_children: bool = True) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "id": project.id,
        "course_id": project.course_id,
        "title": project.title,
        "source_type": project.source_type,
        "source_url": project.source_url,
        "external_video_id": project.external_video_id,
        "thumbnail_url": project.thumbnail_url,
        "author_or_channel": project.author_or_channel,
        "source_file_name": project.source_file_name,
        "source_file_size_bytes": project.source_file_size_bytes,
        "total_duration_seconds": project.total_duration_seconds,
        "total_duration_label": format_timestamp(project.total_duration_seconds),
        "segmentation_mode": project.segmentation_mode,
        "segment_duration_minutes": project.segment_duration_minutes,
        "download_authorized": project.download_authorized,
        "export_blocked_reason": project.export_blocked_reason,
        "metadata_json": project.metadata_json or {},
        "segment_count": len(project.segments),
        "created_at": project.created_at.isoformat(),
        "updated_at": project.updated_at.isoformat(),
    }
    if include_children:
        data["segments"] = [_serialize_segment(s) for s in project.segments]
        data["exports"] = [_serialize_export(j) for j in project.export_jobs[:25]]
    return data


def _replace_project_segments(
    db: Session,
    project: VideoClipProject,
    segments_data: List[Dict[str, Any]],
) -> None:
    db.query(VideoClipSegment).filter(VideoClipSegment.project_id == project.id).delete()
    db.flush()
    for item in segments_data:
        db.add(
            VideoClipSegment(
                project_id=project.id,
                order_index=item["order_index"],
                title=item["title"],
                topic_summary=item["topic_summary"],
                start_sec=item["start_sec"],
                end_sec=item["end_sec"],
                duration_sec=item["duration_sec"],
                segmentation_mode=item["segmentation_mode"],
                key_concepts=item.get("key_concepts", []),
            )
        )


def _get_course_lessons_context(db: Session, course_id: Optional[str]) -> List[Dict[str, Any]]:
    if not course_id:
        return []
    lessons = (
        db.query(Lesson)
        .join(CourseModule, Lesson.module_id == CourseModule.id)
        .filter(CourseModule.course_id == course_id)
        .order_by(CourseModule.order_index, Lesson.order_index)
        .all()
    )
    return [
        {
            "title": ls.title,
            "summary": ls.summary,
            "source_start_sec": ls.source_start_sec,
            "estimated_minutes": ls.estimated_minutes,
        }
        for ls in lessons
    ]


@router.get("/projects")
def list_clip_projects(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    cleanup_expired_exports(db, settings)
    projects = (
        db.query(VideoClipProject)
        .filter(
            VideoClipProject.user_id == user.id,
            VideoClipProject.deleted_at.is_(None),
        )
        .order_by(VideoClipProject.created_at.desc())
        .all()
    )
    return api_success(
        data=[_serialize_project(p, include_children=False) for p in projects],
        message="Study clip projects loaded",
    )


@router.post("/projects/from-youtube", status_code=201)
async def create_youtube_clip_project(
    payload: CreateYouTubeClipProjectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"clips:create:{user.id}", max_requests=25, window_seconds=60)
    info = await inspect_youtube_source(payload.url)
    if info.source_type != "youtube_video" or not info.video_id:
        raise ValidationAppError("Please provide a valid single YouTube video URL for video segmentation.")

    total_duration = info.duration_seconds or payload.duration_seconds_override
    if not total_duration or total_duration <= 0:
        raise ValidationAppError(
            "YouTube did not provide public duration metadata for this video. "
            "Please enter the video duration or create clips from an uploaded video file."
        )

    project = VideoClipProject(
        user_id=user.id,
        title=(payload.title or info.title or "YouTube Study Video").strip()[:255],
        source_type="youtube_video",
        source_url=info.canonical_url,
        external_video_id=info.video_id,
        thumbnail_url=info.thumbnail_url,
        author_or_channel=info.author_or_channel,
        total_duration_seconds=total_duration,
        segmentation_mode=payload.segmentation_mode,
        segment_duration_minutes=payload.segment_duration_minutes,
        download_authorized=False,
        export_blocked_reason=YOUTUBE_EXPORT_BLOCK_REASON,
        transcript_segments=info.transcript_segments or [],
        metadata_json={
            "transcript_available": info.transcript_available,
            "transcript_notice": info.transcript_notice,
        },
    )
    db.add(project)
    db.flush()

    segments_data = await generate_project_segments(
        project,
        payload.segmentation_mode,
        payload.segment_duration_minutes,
        db=db,
    )
    _replace_project_segments(db, project, segments_data)
    db.commit()
    db.refresh(project)

    return api_success(
        data=_serialize_project(project),
        message="YouTube study clip plan generated (timestamp preview enabled; direct MP4 download restricted by YouTube compliance)",
        status_code=201,
    )


@router.post("/projects/from-course/{course_id}", status_code=201)
async def create_or_get_course_clip_project(
    course_id: str,
    payload: Optional[SegmentConfigRequest] = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    course = (
        db.query(Course)
        .filter(Course.id == course_id, Course.deleted_at.is_(None))
        .first()
    )
    if not course:
        raise NotFoundError("Course not found.")
    if course.user_id != user.id:
        raise ForbiddenError("You do not have access to this course.")

    existing = (
        db.query(VideoClipProject)
        .filter(
            VideoClipProject.user_id == user.id,
            VideoClipProject.course_id == course.id,
            VideoClipProject.deleted_at.is_(None),
        )
        .first()
    )
    if existing and payload is None:
        return api_success(data=_serialize_project(existing), message="Course study clip project loaded")

    src = db.query(CourseSource).filter(CourseSource.course_id == course.id).first()
    if not src or src.source_type not in {"youtube_video", "youtube_playlist"}:
        raise ValidationAppError("Only video-based courses support automatic YouTube clip segmentation.")

    video_id = None
    if src.source_url:
        try:
            parsed = await inspect_youtube_source(src.source_url)
            video_id = parsed.video_id
            duration_sec = src.duration_seconds or parsed.duration_seconds
            transcript = src.transcript_segments or parsed.transcript_segments
            thumb = parsed.thumbnail_url
        except Exception:
            duration_sec = src.duration_seconds
            transcript = src.transcript_segments or []
            thumb = None
    else:
        duration_sec = src.duration_seconds
        transcript = src.transcript_segments or []
        thumb = None

    if not duration_sec or duration_sec <= 0:
        if transcript:
            last = transcript[-1]
            duration_sec = int(last.get("start_sec", 0)) + max(1, int(last.get("duration_sec", 1)))
        else:
            duration_sec = max(60, int(course.estimated_total_minutes or 20) * 60)

    mode = payload.segmentation_mode if payload else "fixed"
    minutes = payload.segment_duration_minutes if payload else 20

    if existing:
        project = existing
        project.segmentation_mode = mode
        project.segment_duration_minutes = minutes
        project.total_duration_seconds = duration_sec
    else:
        project = VideoClipProject(
            user_id=user.id,
            course_id=course.id,
            title=course.title[:255],
            source_type="youtube_video",
            source_url=src.source_url,
            external_video_id=video_id,
            thumbnail_url=thumb or (f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg" if video_id else None),
            author_or_channel=src.author_or_channel,
            total_duration_seconds=duration_sec,
            segmentation_mode=mode,
            segment_duration_minutes=minutes,
            download_authorized=False,
            export_blocked_reason=YOUTUBE_EXPORT_BLOCK_REASON,
            transcript_segments=transcript,
            metadata_json=src.metadata_json or {},
        )
        db.add(project)
        db.flush()

    lessons_ctx = _get_course_lessons_context(db, course.id)
    segments_data = await generate_project_segments(
        project,
        mode,
        minutes,
        course_lessons=lessons_ctx,
        db=db,
    )
    _replace_project_segments(db, project, segments_data)
    db.commit()
    db.refresh(project)

    return api_success(data=_serialize_project(project), message="Course study clips ready", status_code=201)


@router.post("/projects/upload", status_code=201)
async def upload_authorized_video_project(
    file: UploadFile = File(...),
    title: Optional[str] = Form(default=None),
    segmentation_mode: Literal["fixed", "ai_topic"] = Form(default="fixed"),
    segment_duration_minutes: int = Form(default=20),
    course_id: Optional[str] = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    rate_limiter.check(f"clips:upload:{user.id}", max_requests=15, window_seconds=60)
    if segment_duration_minutes < 1 or segment_duration_minutes > 240:
        raise ValidationAppError("Segment duration must be between 1 and 240 minutes.")

    if course_id:
        course = (
            db.query(Course)
            .filter(Course.id == course_id, Course.user_id == user.id, Course.deleted_at.is_(None))
            .first()
        )
        if not course:
            raise NotFoundError("Linked course not found.")

    saved_path, byte_size, orig_name, meta = await validate_and_save_video_upload(file, user.id, settings)
    try:
        project_title = (title or Path(orig_name).stem or "Authorized Study Video").strip()[:255]
        project = VideoClipProject(
            user_id=user.id,
            course_id=course_id,
            title=project_title,
            source_type="uploaded_video",
            source_file_path=str(saved_path),
            source_file_name=orig_name[:255],
            source_file_size_bytes=byte_size,
            source_mime_type=file.content_type or "video/mp4",
            total_duration_seconds=meta["duration_seconds"],
            segmentation_mode=segmentation_mode,
            segment_duration_minutes=segment_duration_minutes,
            download_authorized=True,
            export_blocked_reason=None,
            transcript_segments=[],
            metadata_json=meta,
        )
        db.add(project)
        db.flush()

        lessons_ctx = _get_course_lessons_context(db, course_id)
        segments_data = await generate_project_segments(
            project,
            segmentation_mode,
            segment_duration_minutes,
            course_lessons=lessons_ctx,
            db=db,
        )
        _replace_project_segments(db, project, segments_data)
        db.commit()
        db.refresh(project)
    except Exception:
        _safe_unlink(str(saved_path), settings)
        db.rollback()
        raise

    return api_success(
        data=_serialize_project(project),
        message="Authorized video uploaded, inspected, and segmented",
        status_code=201,
    )


@router.get("/projects/{project_id}")
def get_clip_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    cleanup_expired_exports(db, settings)
    project = _get_owned_project(db, project_id, user.id)
    return api_success(data=_serialize_project(project), message="Study clip project loaded")


@router.post("/projects/{project_id}/segment")
async def regenerate_project_segments(
    project_id: str,
    payload: SegmentConfigRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_owned_project(db, project_id, user.id)
    project.segmentation_mode = payload.segmentation_mode
    project.segment_duration_minutes = payload.segment_duration_minutes

    lessons_ctx = _get_course_lessons_context(db, project.course_id)
    segments_data = await generate_project_segments(
        project,
        payload.segmentation_mode,
        payload.segment_duration_minutes,
        course_lessons=lessons_ctx,
        db=db,
    )
    _replace_project_segments(db, project, segments_data)
    db.commit()
    db.refresh(project)

    return api_success(data=_serialize_project(project), message="Study segments updated")


@router.get("/projects/{project_id}/stream")
def stream_authorized_video(
    project_id: str,
    request: Request,
    range_header: Optional[str] = Header(default=None, alias="Range"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = _get_owned_project(db, project_id, user.id)
    if not project.download_authorized or project.source_type != "uploaded_video" or not project.source_file_path:
        raise ForbiddenError(project.export_blocked_reason or YOUTUBE_EXPORT_BLOCK_REASON)

    file_path = Path(project.source_file_path).resolve()
    if not file_path.is_file():
        raise NotFoundError("Source video file not found.")

    file_size = file_path.stat().st_size
    media_type = project.source_mime_type or "video/mp4"
    if media_type == "application/octet-stream":
        media_type = "video/mp4"

    if not range_header:
        return FileResponse(file_path, media_type=media_type)

    # Parse HTTP Range: bytes=start-end
    try:
        units, rng = range_header.split("=", 1)
        if units.strip().lower() != "bytes":
            raise ValueError("Invalid range unit")
        start_str, end_str = rng.split("-", 1)
        start = int(start_str) if start_str else 0
        end = int(end_str) if end_str else file_size - 1
        end = min(end, file_size - 1)
        if start < 0 or start > end or start >= file_size:
            raise ValueError("Range out of bounds")
    except ValueError:
        raise ValidationAppError("Invalid Range header.")

    chunk_len = end - start + 1

    def iter_bytes():
        with file_path.open("rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                buf = f.read(min(65536, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_len),
    }
    return StreamingResponse(iter_bytes(), status_code=206, media_type=media_type, headers=headers)


@router.delete("/projects/{project_id}")
def delete_clip_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    project = _get_owned_project(db, project_id, user.id)
    for job in project.export_jobs:
        _safe_unlink(job.output_file_path, settings)
        job.output_file_path = None
        job.status = "expired"
        job.cleaned_up_at = utc_now()
    _safe_unlink(project.source_file_path, settings)
    project.source_file_path = None
    project.deleted_at = utc_now()
    db.commit()
    return api_success(data=None, message="Study clip project deleted and temporary files cleaned up")


@router.post("/exports", status_code=202)
def create_clip_exports(
    payload: CreateExportRequest,
    background_tasks: BackgroundTasks,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rate_limiter.check(f"clips:export:{user.id}", max_requests=25, window_seconds=60)
    project = _get_owned_project(db, payload.project_id, user.id)

    if not project.download_authorized or project.source_type != "uploaded_video":
        raise ForbiddenError(project.export_blocked_reason or YOUTUBE_EXPORT_BLOCK_REASON)
    if not project.source_file_path or not Path(project.source_file_path).is_file():
        raise ValidationAppError("Authorized source video file is unavailable for clipping.")

    created_jobs: List[VideoClipExportJob] = []

    if payload.segment_ids:
        segments = (
            db.query(VideoClipSegment)
            .filter(
                VideoClipSegment.project_id == project.id,
                VideoClipSegment.id.in_(payload.segment_ids),
            )
            .order_by(VideoClipSegment.order_index)
            .all()
        )
        if not segments:
            raise ValidationAppError("No matching study segments found for export.")
        for seg in segments:
            start_s, end_s, dur_s = validate_segment_timestamps(
                seg.start_sec, seg.end_sec, project.total_duration_seconds
            )
            job = VideoClipExportJob(
                user_id=user.id,
                project_id=project.id,
                segment_id=seg.id,
                title=seg.title,
                start_sec=start_s,
                end_sec=end_s,
                duration_sec=dur_s,
                status="queued",
                progress_percent=0,
            )
            db.add(job)
            created_jobs.append(job)
    elif payload.start_sec is not None and payload.end_sec is not None:
        start_s, end_s, dur_s = validate_segment_timestamps(
            payload.start_sec, payload.end_sec, project.total_duration_seconds
        )
        job = VideoClipExportJob(
            user_id=user.id,
            project_id=project.id,
            segment_id=None,
            title=(payload.custom_title or f"Custom Clip {format_timestamp(start_s)}–{format_timestamp(end_s)}").strip()[:255],
            start_sec=start_s,
            end_sec=end_s,
            duration_sec=dur_s,
            status="queued",
            progress_percent=0,
        )
        db.add(job)
        created_jobs.append(job)
    else:
        raise ValidationAppError("Select one or more segments, or specify valid custom start/end timestamps.")

    db.commit()
    for job in created_jobs:
        db.refresh(job)
        background_tasks.add_task(run_export_job, job.id)

    return api_success(
        data=[_serialize_export(j) for j in created_jobs],
        message=f"Queued {len(created_jobs)} video clip export job(s)",
        status_code=202,
    )


@router.get("/exports/{export_id}")
def get_export_status(
    export_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    cleanup_expired_exports(db, settings)
    job = _get_owned_export(db, export_id, user.id)
    return api_success(data=_serialize_export(job), message="Export status retrieved")


@router.get("/exports/{export_id}/download")
def download_exported_clip(
    export_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    cleanup_expired_exports(db, settings)
    job = _get_owned_export(db, export_id, user.id)

    if job.status == "expired":
        raise ConflictError("This exported video clip has expired and was cleaned up. Re-export the segment to download it.")
    if job.status == "failed":
        raise ConflictError(job.error_message or "This export job failed.")
    if job.status != "completed":
        raise ConflictError("Clip export is still processing.")
    if not job.output_file_path:
        raise NotFoundError("Exported MP4 file is missing.")

    file_path = Path(job.output_file_path).resolve()
    if not file_path.is_file() or file_path.stat().st_size == 0:
        raise NotFoundError("Exported MP4 file could not be located on disk.")

    return FileResponse(
        path=file_path,
        media_type="video/mp4",
        filename=job.output_file_name or "study_clip.mp4",
    )


@router.delete("/exports/{export_id}")
def delete_export_job(
    export_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    job = _get_owned_export(db, export_id, user.id)
    _safe_unlink(job.output_file_path, settings)
    db.delete(job)
    db.commit()
    return api_success(data=None, message="Export file cleaned up and removed")


@router.post("/exports/cleanup")
def trigger_export_cleanup(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    cleaned = cleanup_expired_exports(db, settings)
    return api_success(data={"cleaned_count": cleaned}, message=f"Cleaned up {cleaned} expired clip export(s)")
