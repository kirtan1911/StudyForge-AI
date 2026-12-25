import asyncio
from datetime import timedelta
import json
import logging
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple
from fastapi import UploadFile
from sqlalchemy.orm import Session
from app.ai.providers import AIService, _extract_json_block
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.core.exceptions import AppError, ValidationAppError
from app.core.security import utc_now
from app.models.clips import VideoClipExportJob, VideoClipProject

logger = logging.getLogger("studyforge.clips")

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
ALLOWED_VIDEO_MIMES = {
    "video/mp4",
    "video/quicktime",
    "video/webm",
    "video/x-matroska",
    "video/x-m4v",
    "application/octet-stream",
}
YOUTUBE_EXPORT_BLOCK_REASON = (
    "YouTube Terms of Service & copyright compliance: direct MP4 extraction or scraping "
    "of YouTube video streams is disabled. Use timestamp-bounded YouTube playback and "
    "study chapter navigation below, or upload a video file you own or are licensed to clip."
)

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "your", "have", "will", "about",
    "into", "what", "when", "where", "which", "there", "their", "they", "them", "then",
    "than", "been", "being", "were", "are", "was", "is", "it", "its", "you", "can",
    "could", "would", "should", "here", "also", "just", "more", "some", "such", "how",
    "why", "all", "any", "each", "other", "make", "like", "very", "only", "most", "much",
}


def get_clip_storage_root(settings: Optional[Settings] = None) -> Path:
    cfg = settings or get_settings()
    root = Path(cfg.CLIP_STORAGE_DIR).resolve()
    (root / "sources").mkdir(parents=True, exist_ok=True)
    (root / "exports").mkdir(parents=True, exist_ok=True)
    return root


def _safe_unlink(path_str: Optional[str], settings: Optional[Settings] = None) -> bool:
    if not path_str:
        return False
    try:
        root = get_clip_storage_root(settings)
        target = Path(path_str).resolve()
        # Containment check prevents deleting anything outside clip storage
        if root != target and root not in target.parents:
            logger.warning("Refused to delete path outside clip storage: %s", target)
            return False
        if target.is_file():
            target.unlink(missing_ok=True)
            return True
    except Exception:
        logger.exception("Error unlinking clip storage file %s", path_str)
    return False


def format_timestamp(sec: int) -> str:
    sec = max(0, int(sec))
    hours, rem = divmod(sec, 3600)
    minutes, seconds = divmod(rem, 60)
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{minutes:02d}:{seconds:02d}"


def _has_valid_video_magic(header: bytes, ext: str) -> bool:
    if len(header) < 12:
        return False
    if ext in {".mp4", ".mov", ".m4v"}:
        # ISO BMFF box: bytes 4..8 are 'ftyp'
        return header[4:8] == b"ftyp"
    if ext in {".webm", ".mkv"}:
        # EBML magic bytes
        return header[:4] == b"\x1a\x45\xdf\xa3"
    return False


def probe_video_file(file_path: Path) -> Dict[str, Any]:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        raise AppError("ffprobe binary is not available on the server.", status_code=503, code="VIDEO_TOOL_MISSING")
    cmd = [
        ffprobe_bin,
        "-v",
        "quiet",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        raise ValidationAppError("Could not inspect uploaded video file. Ensure it is a valid MP4/MOV/WebM/MKV video.")

    try:
        info = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise ValidationAppError("Uploaded video metadata could not be parsed.") from exc

    streams = info.get("streams") or []
    fmt = info.get("format") or {}
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video_stream:
        raise ValidationAppError("Uploaded file does not contain a video stream.")

    dur_raw = fmt.get("duration") or video_stream.get("duration")
    try:
        dur_float = float(dur_raw or 0)
    except (TypeError, ValueError):
        dur_float = 0.0
    if dur_float <= 0:
        raise ValidationAppError("Uploaded video has zero or unreadable duration.")

    return {
        "duration_seconds": max(1, int(round(dur_float))),
        "duration_exact": round(dur_float, 3),
        "width": video_stream.get("width"),
        "height": video_stream.get("height"),
        "video_codec": video_stream.get("codec_name"),
        "audio_codec": audio_stream.get("codec_name") if audio_stream else None,
        "has_audio": audio_stream is not None,
    }


async def validate_and_save_video_upload(
    file: UploadFile,
    user_id: str,
    settings: Optional[Settings] = None,
) -> Tuple[Path, int, str, Dict[str, Any]]:
    cfg = settings or get_settings()
    orig_name = Path(file.filename or "study_video.mp4").name
    ext = Path(orig_name).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise ValidationAppError(
            f"Unsupported video format '{ext or 'unknown'}'. Upload .mp4, .mov, .webm, .mkv, or .m4v."
        )

    content_type = (file.content_type or "application/octet-stream").lower().split(";")[0].strip()
    if content_type and content_type not in ALLOWED_VIDEO_MIMES:
        raise ValidationAppError(f"Unsupported video MIME type '{content_type}'.")

    root = get_clip_storage_root(cfg)
    user_dir = root / "sources" / user_id
    user_dir.mkdir(parents=True, exist_ok=True)
    safe_filename = f"{secrets.token_hex(12)}{ext}"
    dest = (user_dir / safe_filename).resolve()

    max_bytes = cfg.max_video_upload_bytes
    total_bytes = 0
    header = bytearray()

    try:
        with dest.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 256)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if len(header) < 32:
                    header.extend(chunk[: 32 - len(header)])
                if total_bytes > max_bytes:
                    raise AppError(
                        f"Video exceeds the {cfg.MAX_VIDEO_UPLOAD_SIZE_MB} MB upload limit.",
                        status_code=413,
                        code="PAYLOAD_TOO_LARGE",
                    )
                out.write(chunk)
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    if total_bytes < 64:
        dest.unlink(missing_ok=True)
        raise ValidationAppError("Uploaded video file is empty or too small.")

    if not _has_valid_video_magic(bytes(header), ext):
        dest.unlink(missing_ok=True)
        raise ValidationAppError("File header signature does not match the declared video container.")

    try:
        meta = probe_video_file(dest)
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    return dest, total_bytes, orig_name, meta


def _extract_slice_keywords(texts: List[str], limit: int = 4) -> List[str]:
    counts: Dict[str, int] = {}
    for t in texts:
        for word in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", t):
            lw = word.lower()
            if lw in STOPWORDS:
                continue
            counts[word] = counts.get(word, 0) + 1
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
    return [k for k, _ in ranked[:limit]]


def _summarize_slice_text(
    transcript_segments: Optional[List[Dict[str, Any]]],
    start_sec: int,
    end_sec: int,
    fallback_title: str,
) -> Tuple[str, List[str]]:
    if not transcript_segments:
        return (
            f"Focused study window from {format_timestamp(start_sec)} to {format_timestamp(end_sec)} ({fallback_title}).",
            [],
        )
    slice_lines = [
        str(seg.get("text", "")).strip()
        for seg in transcript_segments
        if seg.get("text")
        and int(seg.get("start_sec", 0)) < end_sec
        and (int(seg.get("start_sec", 0)) + max(1, int(seg.get("duration_sec", 1)))) > start_sec
    ]
    if not slice_lines:
        return (
            f"Focused study window from {format_timestamp(start_sec)} to {format_timestamp(end_sec)}.",
            [],
        )
    joined = " ".join(slice_lines)
    snippet = joined[:240].strip()
    if len(joined) > 240:
        snippet += "..."
    concepts = _extract_slice_keywords(slice_lines)
    return snippet, concepts


def build_fixed_segments(
    total_duration_seconds: int,
    segment_duration_minutes: int,
    *,
    video_title: str,
    transcript_segments: Optional[List[Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    if total_duration_seconds <= 0:
        raise ValidationAppError("Total video duration must be greater than 0 seconds.")
    if segment_duration_minutes < 1 or segment_duration_minutes > 240:
        raise ValidationAppError("Segment duration must be between 1 and 240 minutes.")

    chunk_sec = segment_duration_minutes * 60
    segments: List[Dict[str, Any]] = []
    start = 0
    idx = 1
    while start < total_duration_seconds:
        end = min(total_duration_seconds, start + chunk_sec)
        dur = end - start
        summary, concepts = _summarize_slice_text(transcript_segments, start, end, video_title)
        title = f"Segment {idx}: {format_timestamp(start)} – {format_timestamp(end)}"
        segments.append(
            {
                "order_index": idx,
                "title": title[:255],
                "topic_summary": summary,
                "start_sec": start,
                "end_sec": end,
                "duration_sec": dur,
                "segmentation_mode": "fixed",
                "key_concepts": concepts,
            }
        )
        start = end
        idx += 1
    return segments


def _normalize_ai_segments(
    raw_items: List[Dict[str, Any]],
    total_duration_seconds: int,
    transcript_segments: Optional[List[Dict[str, Any]]],
) -> List[Dict[str, Any]]:
    cleaned: List[Dict[str, Any]] = []
    prev_end = 0
    for item in raw_items:
        try:
            s = int(item.get("start_sec", prev_end))
            e = int(item.get("end_sec", 0))
        except (TypeError, ValueError):
            continue
        s = max(prev_end, min(s, total_duration_seconds - 1))
        e = max(s + 1, min(e, total_duration_seconds))
        if s >= total_duration_seconds:
            break
        if prev_end == 0 and s > 0:
            s = 0
        else:
            s = prev_end
        title = str(item.get("title") or f"Topic {len(cleaned) + 1}").strip()[:255]
        summary = str(item.get("topic_summary") or "").strip()
        concepts = item.get("key_concepts") if isinstance(item.get("key_concepts"), list) else []
        if not summary:
            summary, derived = _summarize_slice_text(transcript_segments, s, e, title)
            if not concepts:
                concepts = derived
        cleaned.append(
            {
                "order_index": len(cleaned) + 1,
                "title": title,
                "topic_summary": summary,
                "start_sec": s,
                "end_sec": e,
                "duration_sec": e - s,
                "segmentation_mode": "ai_topic",
                "key_concepts": [str(c)[:60] for c in concepts[:6]],
            }
        )
        prev_end = e
        if prev_end >= total_duration_seconds:
            break

    if not cleaned:
        return []
    # Guarantee exact final timestamp covers remainder
    cleaned[-1]["end_sec"] = total_duration_seconds
    cleaned[-1]["duration_sec"] = total_duration_seconds - cleaned[-1]["start_sec"]
    return cleaned


async def build_ai_topic_segments(
    total_duration_seconds: int,
    segment_duration_minutes: int,
    *,
    video_title: str,
    transcript_segments: Optional[List[Dict[str, Any]]] = None,
    course_lessons: Optional[List[Dict[str, Any]]] = None,
    db: Optional[Session] = None,
    user_id: Optional[str] = None,
    course_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if total_duration_seconds <= 0:
        raise ValidationAppError("Total video duration must be greater than 0 seconds.")
    if segment_duration_minutes < 1 or segment_duration_minutes > 240:
        raise ValidationAppError("Segment duration must be between 1 and 240 minutes.")

    target_sec = segment_duration_minutes * 60
    ai = AIService()

    # Use live LLM provider when configured and transcript/lessons provide context
    if ai.active_provider != "mock" and (transcript_segments or course_lessons):
        context_lines: List[str] = []
        if transcript_segments:
            step = max(1, len(transcript_segments) // 60)
            for seg in transcript_segments[::step][:60]:
                context_lines.append(
                    f"[{int(seg.get('start_sec', 0))}s] {str(seg.get('text', ''))[:160]}"
                )
        elif course_lessons:
            for ls in course_lessons[:24]:
                context_lines.append(
                    f"[{int(ls.get('source_start_sec') or 0)}s] {ls.get('title')}: {ls.get('summary', '')[:140]}"
                )

        sys_prompt = (
            "You are an expert educational video segmenter. Divide the video into coherent topic "
            "chapters near the requested target duration. Return strictly JSON: "
            '{"segments": [{"title": "...", "topic_summary": "...", "start_sec": 0, "end_sec": 1200, "key_concepts": ["..."]}]}'
        )
        usr_prompt = (
            f"Video title: {video_title}\n"
            f"Total duration seconds: {total_duration_seconds}\n"
            f"Target segment duration minutes: {segment_duration_minutes} ({target_sec}s)\n"
            "Transcript/Lesson cues:\n" + "\n".join(context_lines)
        )
        try:
            raw, is_mock = await ai.complete_text(
                sys_prompt,
                usr_prompt,
                operation="video_topic_segmentation",
                db=db,
                user_id=user_id,
                course_id=course_id,
                json_mode=True,
            )
            if not is_mock and raw.strip():
                parsed = _extract_json_block(raw)
                items = parsed.get("segments") if isinstance(parsed, dict) else parsed
                if isinstance(items, list):
                    normalized = _normalize_ai_segments(items, total_duration_seconds, transcript_segments)
                    if normalized:
                        return normalized
        except Exception:
            logger.exception("AI topic segmentation failed; using deterministic topic segmentation")

    # Deterministic topic segmentation using course lessons or transcript cues
    if course_lessons:
        timed_lessons = sorted(
            [ls for ls in course_lessons if ls.get("source_start_sec") is not None],
            key=lambda x: int(x["source_start_sec"]),
        )
        if len(timed_lessons) >= 2:
            raw_topics: List[Dict[str, Any]] = []
            for idx, ls in enumerate(timed_lessons):
                s = max(0, int(ls["source_start_sec"]))
                e = (
                    int(timed_lessons[idx + 1]["source_start_sec"])
                    if idx + 1 < len(timed_lessons)
                    else total_duration_seconds
                )
                if e > s and s < total_duration_seconds:
                    raw_topics.append(
                        {
                            "title": f"Topic {len(raw_topics) + 1}: {ls['title']}",
                            "topic_summary": ls.get("summary") or "",
                            "start_sec": s,
                            "end_sec": min(total_duration_seconds, e),
                            "key_concepts": [],
                        }
                    )
            normalized = _normalize_ai_segments(raw_topics, total_duration_seconds, transcript_segments)
            if normalized:
                return normalized

    # Scan transcript pauses or cue phrases near target_sec
    cue_re = re.compile(r"\b(chapter|module|section|part|next|now let|summary|conclusion|example|concept)\b", re.I)
    segments: List[Dict[str, Any]] = []
    start = 0
    idx = 1
    while start < total_duration_seconds:
        ideal_end = start + target_sec
        if ideal_end >= total_duration_seconds or (total_duration_seconds - ideal_end) < max(30, int(target_sec * 0.2)):
            end = total_duration_seconds
        else:
            min_bound = start + max(30, int(target_sec * 0.65))
            max_bound = min(total_duration_seconds - 15, start + int(target_sec * 1.25))
            chosen_end = ideal_end
            if transcript_segments and min_bound < max_bound:
                best_score = -1
                for seg in transcript_segments:
                    t_sec = int(seg.get("start_sec", 0))
                    if min_bound <= t_sec <= max_bound:
                        txt = str(seg.get("text", ""))
                        score = 2 if cue_re.search(txt) else 1
                        dist_penalty = abs(t_sec - ideal_end) / max(1, target_sec)
                        weighted = score - dist_penalty * 0.5
                        if weighted > best_score:
                            best_score = weighted
                            chosen_end = t_sec
            end = min(total_duration_seconds, max(start + 1, chosen_end))

        summary, concepts = _summarize_slice_text(transcript_segments, start, end, video_title)
        topic_label = ", ".join(concepts[:2]) if concepts else f"Part {idx}"
        segments.append(
            {
                "order_index": idx,
                "title": f"Chapter {idx}: {topic_label}"[:255],
                "topic_summary": summary,
                "start_sec": start,
                "end_sec": end,
                "duration_sec": end - start,
                "segmentation_mode": "ai_topic",
                "key_concepts": concepts,
            }
        )
        start = end
        idx += 1

    return segments


async def generate_project_segments(
    project: VideoClipProject,
    mode: str,
    segment_duration_minutes: int,
    *,
    course_lessons: Optional[List[Dict[str, Any]]] = None,
    db: Optional[Session] = None,
) -> List[Dict[str, Any]]:
    if mode == "ai_topic":
        return await build_ai_topic_segments(
            project.total_duration_seconds,
            segment_duration_minutes,
            video_title=project.title,
            transcript_segments=project.transcript_segments,
            course_lessons=course_lessons,
            db=db,
            user_id=project.user_id,
            course_id=project.course_id,
        )
    return build_fixed_segments(
        project.total_duration_seconds,
        segment_duration_minutes,
        video_title=project.title,
        transcript_segments=project.transcript_segments,
    )


def validate_segment_timestamps(start_sec: int, end_sec: int, total_duration_seconds: int) -> Tuple[int, int, int]:
    if start_sec < 0 or end_sec <= start_sec:
        raise ValidationAppError("Invalid timestamps: end timestamp must be strictly greater than start timestamp.")
    if end_sec > total_duration_seconds:
        raise ValidationAppError(
            f"Invalid timestamps: end timestamp ({end_sec}s) exceeds total video duration ({total_duration_seconds}s)."
        )
    return start_sec, end_sec, end_sec - start_sec


def cleanup_expired_exports(db: Session, settings: Optional[Settings] = None) -> int:
    now = utc_now()
    expired_jobs = (
        db.query(VideoClipExportJob)
        .filter(
            VideoClipExportJob.status == "completed",
            VideoClipExportJob.expires_at.isnot(None),
            VideoClipExportJob.expires_at <= now,
        )
        .all()
    )
    cleaned = 0
    for job in expired_jobs:
        _safe_unlink(job.output_file_path, settings)
        job.output_file_path = None
        job.status = "expired"
        job.cleaned_up_at = now
        cleaned += 1
    if cleaned:
        db.commit()
    return cleaned


def run_export_job(export_job_id: str) -> None:
    """Executes an authorized FFmpeg MP4 clipping job synchronously in a background task."""
    settings = get_settings()
    db = SessionLocal()
    output_path: Optional[Path] = None
    try:
        job = db.query(VideoClipExportJob).filter(VideoClipExportJob.id == export_job_id).first()
        if not job:
            return
        project = (
            db.query(VideoClipProject)
            .filter(VideoClipProject.id == job.project_id, VideoClipProject.deleted_at.is_(None))
            .first()
        )
        if not project:
            job.status = "failed"
            job.error_message = "Source video project was deleted before export could begin."
            db.commit()
            return

        if not project.download_authorized or project.source_type != "uploaded_video" or not project.source_file_path:
            job.status = "failed"
            job.error_message = project.export_blocked_reason or YOUTUBE_EXPORT_BLOCK_REASON
            db.commit()
            return

        src_path = Path(project.source_file_path).resolve()
        if not src_path.is_file():
            job.status = "failed"
            job.error_message = "Authorized source video file is no longer available on disk."
            db.commit()
            return

        ffmpeg_bin = shutil.which("ffmpeg")
        if not ffmpeg_bin:
            job.status = "failed"
            job.error_message = "FFmpeg binary is not installed on the server."
            db.commit()
            return

        try:
            start_s, end_s, dur_s = validate_segment_timestamps(
                job.start_sec, job.end_sec, project.total_duration_seconds
            )
        except ValidationAppError as exc:
            job.status = "failed"
            job.error_message = exc.message
            db.commit()
            return

        root = get_clip_storage_root(settings)
        export_dir = root / "exports" / job.user_id
        export_dir.mkdir(parents=True, exist_ok=True)
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", job.title).strip("_")[:48] or "study_clip"
        out_name = f"{slug}_{format_timestamp(start_s).replace(':', '-')}_to_{format_timestamp(end_s).replace(':', '-')}.mp4"
        output_path = (export_dir / f"{job.id}_{out_name}").resolve()

        job.status = "processing"
        job.progress_percent = 5
        job.output_file_name = out_name
        db.commit()

        cmd = [
            ffmpeg_bin,
            "-y",
            "-nostdin",
            "-hide_banner",
            "-loglevel",
            "error",
            "-ss",
            str(start_s),
            "-i",
            str(src_path),
            "-t",
            str(dur_s),
            "-map",
            "0:v:0",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "22",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            "-progress",
            "pipe:1",
            "-nostats",
            str(output_path),
        ]

        with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err_file:
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE,
                stderr=err_file,
                text=True,
                encoding="utf-8",
                errors="replace",
            )

            last_reported = 5
            if proc.stdout:
                for line in proc.stdout:
                    line = line.strip()
                    if line.startswith("out_time_us="):
                        try:
                            us = int(line.split("=", 1)[1])
                            pct = min(98, max(5, int((us / 1_000_000.0 / max(1, dur_s)) * 100)))
                            if pct >= last_reported + 10:
                                last_reported = pct
                                job.progress_percent = pct
                                db.commit()
                        except ValueError:
                            pass

            proc.wait(timeout=600)
            err_file.seek(0)
            stderr_text = err_file.read()

        if proc.returncode != 0 or not output_path.is_file() or output_path.stat().st_size == 0:
            _safe_unlink(str(output_path), settings)
            err_tail = (stderr_text or "FFmpeg failed to encode clip.").strip().splitlines()[-3:]
            job.status = "failed"
            job.progress_percent = 0
            job.error_message = " | ".join(err_tail)[:500] or "FFmpeg export failed."
            db.commit()
            return

        file_size = output_path.stat().st_size
        job.output_file_path = str(output_path)
        job.output_file_size_bytes = file_size
        job.status = "completed"
        job.progress_percent = 100
        job.expires_at = utc_now() + timedelta(hours=settings.CLIP_EXPORT_TTL_HOURS)
        job.error_message = None
        db.commit()
    except Exception as exc:
        logger.exception("Unhandled error in video clip export job %s", export_job_id)
        if output_path:
            _safe_unlink(str(output_path), settings)
        try:
            job = db.query(VideoClipExportJob).filter(VideoClipExportJob.id == export_job_id).first()
            if job:
                job.status = "failed"
                job.progress_percent = 0
                job.error_message = f"Export processing error: {str(exc)[:300]}"
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()
