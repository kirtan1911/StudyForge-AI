from datetime import timedelta
import os
from pathlib import Path
import shutil
import subprocess
import pytest
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import utc_now
from app.ingestion.youtube import YouTubeInspectResult
from app.models.clips import VideoClipExportJob
from app.modules.clips.service import (
    YOUTUBE_EXPORT_BLOCK_REASON,
    build_fixed_segments,
    probe_video_file,
    run_export_job,
    validate_segment_timestamps,
)
from app.core.exceptions import ValidationAppError


def _register_and_auth(client, email: str):
    r = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "StrongPassword123!", "full_name": "Clip Tester"},
    )
    assert r.status_code == 201, r.text
    csrf = client.cookies.get("sf_csrf")
    assert csrf
    return {"X-CSRF-Token": csrf}


def _generate_sample_mp4(dest: Path, duration_sec: int = 10) -> Path:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        pytest.skip("FFmpeg binary not found on PATH")
    cmd = [
        ffmpeg_bin,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={duration_sec}:size=320x240:rate=15",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration_sec}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(dest),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    assert res.returncode == 0, res.stderr
    return dest


def test_fixed_segmentation_durations_and_remainder():
    # 2-hour video (7200s) divided into 20-minute sections -> 6 exact 20-minute segments
    seg_2h = build_fixed_segments(7200, 20, video_title="2h Lecture")
    assert len(seg_2h) == 6
    assert [(s["start_sec"], s["end_sec"], s["duration_sec"]) for s in seg_2h] == [
        (0, 1200, 1200),
        (1200, 2400, 1200),
        (2400, 3600, 1200),
        (3600, 4800, 1200),
        (4800, 6000, 1200),
        (6000, 7200, 1200),
    ]

    # 45-minute video (2700s) divided into 20-minute sections -> 20m + 20m + 5m remainder
    seg_45m = build_fixed_segments(2700, 20, video_title="45m Lecture")
    assert len(seg_45m) == 3
    assert [(s["start_sec"], s["end_sec"], s["duration_sec"]) for s in seg_45m] == [
        (0, 1200, 1200),
        (1200, 2400, 1200),
        (2400, 2700, 300),
    ]

    # 10-minute video (600s) divided into 5-minute sections -> 2 exact 5-minute segments
    seg_10m = build_fixed_segments(600, 5, video_title="10m Lecture")
    assert len(seg_10m) == 2
    assert [(s["start_sec"], s["end_sec"], s["duration_sec"]) for s in seg_10m] == [
        (0, 300, 300),
        (300, 600, 300),
    ]

    # Custom duration (17 minutes = 1020s) on a 40-minute (2400s) video -> 17m + 17m + 6m
    seg_custom = build_fixed_segments(2400, 17, video_title="40m Custom")
    assert len(seg_custom) == 3
    assert [(s["start_sec"], s["end_sec"], s["duration_sec"]) for s in seg_custom] == [
        (0, 1020, 1020),
        (1020, 2040, 1020),
        (2040, 2400, 360),
    ]


def test_invalid_timestamps_validation():
    with pytest.raises(ValidationAppError):
        validate_segment_timestamps(-5, 60, 600)
    with pytest.raises(ValidationAppError):
        validate_segment_timestamps(120, 120, 600)
    with pytest.raises(ValidationAppError):
        validate_segment_timestamps(200, 100, 600)
    with pytest.raises(ValidationAppError):
        validate_segment_timestamps(100, 700, 600)
    assert validate_segment_timestamps(10, 50, 600) == (10, 50, 40)


def test_youtube_source_segmentation_and_compliance_block(client, monkeypatch):
    headers = _register_and_auth(client, "yt_compliance@example.com")

    async def fake_inspect_youtube(url: str):
        return YouTubeInspectResult(
            source_type="youtube_video",
            canonical_url="https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            video_id="dQw4w9WgXcQ",
            playlist_id=None,
            title="Full 2-Hour Machine Learning Bootcamp",
            author_or_channel="ML Academy",
            thumbnail_url="https://i.ytimg.com/vi/dQw4w9WgXcQ/hqdefault.jpg",
            duration_seconds=7200,
            transcript_available=True,
            transcript_notice="Retrieved transcript segments.",
            raw_text="Introduction to regression. Next chapter gradient descent.",
            transcript_segments=[
                {"start_sec": 0, "duration_sec": 120, "text": "Introduction to linear regression basics."},
                {"start_sec": 1150, "duration_sec": 120, "text": "Chapter 2: gradient descent optimization."},
                {"start_sec": 2410, "duration_sec": 120, "text": "Chapter 3: neural network backpropagation."},
            ],
        )

    monkeypatch.setattr("app.modules.clips.router.inspect_youtube_source", fake_inspect_youtube)

    # Create 2-hour YouTube clip project split into 20m segments
    res = client.post(
        "/api/v1/clips/projects/from-youtube",
        headers=headers,
        json={
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "segmentation_mode": "fixed",
            "segment_duration_minutes": 20,
        },
    )
    assert res.status_code == 201, res.text
    proj = res.json()["data"]
    assert proj["source_type"] == "youtube_video"
    assert proj["download_authorized"] is False
    assert proj["export_blocked_reason"] == YOUTUBE_EXPORT_BLOCK_REASON
    assert proj["total_duration_seconds"] == 7200
    assert len(proj["segments"]) == 6

    # Re-segment into AI Topic Chapters with custom 25-minute target duration
    re_res = client.post(
        f"/api/v1/clips/projects/{proj['id']}/segment",
        headers=headers,
        json={"segmentation_mode": "ai_topic", "segment_duration_minutes": 25},
    )
    assert re_res.status_code == 200, re_res.text
    re_proj = re_res.json()["data"]
    assert re_proj["segmentation_mode"] == "ai_topic"
    assert re_proj["segments"][0]["start_sec"] == 0
    assert re_proj["segments"][-1]["end_sec"] == 7200

    # Strictly block MP4 export & direct stream for YouTube sources
    export_attempt = client.post(
        "/api/v1/clips/exports",
        headers=headers,
        json={"project_id": proj["id"], "segment_ids": [re_proj["segments"][0]["id"]]},
    )
    assert export_attempt.status_code == 403
    assert "YouTube Terms of Service" in export_attempt.json()["message"]

    stream_attempt = client.get(f"/api/v1/clips/projects/{proj['id']}/stream")
    assert stream_attempt.status_code == 403


def test_upload_security_rejects_oversize_and_invalid_magic_bytes(client, tmp_path, monkeypatch):
    headers = _register_and_auth(client, "upload_sec@example.com")
    monkeypatch.setenv("CLIP_STORAGE_DIR", str(tmp_path / "clip_store"))
    monkeypatch.setenv("MAX_VIDEO_UPLOAD_SIZE_MB", "1")
    get_settings.cache_clear()

    try:
        # 1. Spoofed .mp4 with invalid file header signature
        bad_file = ("fake.mp4", b"NOT_A_REAL_VIDEO_HEADER" * 10, "video/mp4")
        res_bad = client.post(
            "/api/v1/clips/projects/upload",
            headers=headers,
            files={"file": bad_file},
            data={"segmentation_mode": "fixed", "segment_duration_minutes": "5"},
        )
        assert res_bad.status_code == 422

        # 2. Large file exceeding 1 MB test limit -> 413 PAYLOAD_TOO_LARGE
        oversize_payload = b"\x00\x00\x00\x18ftypmp42" + (b"A" * (1_200_000))
        res_big = client.post(
            "/api/v1/clips/projects/upload",
            headers=headers,
            files={"file": ("huge.mp4", oversize_payload, "video/mp4")},
            data={"segmentation_mode": "fixed", "segment_duration_minutes": "5"},
        )
        assert res_big.status_code == 413
    finally:
        get_settings.cache_clear()


def test_authorized_video_upload_preview_ffmpeg_export_download_and_cleanup(
    client, tmp_path, monkeypatch
):
    headers = _register_and_auth(client, "real_ffmpeg@example.com")
    storage_dir = tmp_path / "clip_store_real"
    monkeypatch.setenv("CLIP_STORAGE_DIR", str(storage_dir))
    monkeypatch.setenv("MAX_VIDEO_UPLOAD_SIZE_MB", "50")
    get_settings.cache_clear()

    try:
        sample_src = _generate_sample_mp4(tmp_path / "lecture_sample.mp4", duration_sec=10)
        with sample_src.open("rb") as f:
            upload_res = client.post(
                "/api/v1/clips/projects/upload",
                headers=headers,
                files={"file": ("lecture_sample.mp4", f.read(), "video/mp4")},
                data={
                    "title": "Sample Systems Lecture",
                    "segmentation_mode": "fixed",
                    "segment_duration_minutes": "5",
                },
            )
        assert upload_res.status_code == 201, upload_res.text
        proj = upload_res.json()["data"]
        assert proj["download_authorized"] is True
        assert proj["total_duration_seconds"] == 10
        assert len(proj["segments"]) == 1

        # HTTP Range video preview streaming works
        stream_res = client.get(
            f"/api/v1/clips/projects/{proj['id']}/stream",
            headers={"Range": "bytes=0-1023"},
        )
        assert stream_res.status_code == 206
        assert stream_res.headers["content-range"].startswith("bytes 0-1023/")
        assert stream_res.content[4:8] == b"ftyp"

        # Invalid custom export timestamps rejected
        bad_ts_res = client.post(
            "/api/v1/clips/exports",
            headers=headers,
            json={"project_id": proj["id"], "start_sec": 5, "end_sec": 99},
        )
        assert bad_ts_res.status_code == 422

        # Export an actual 4-second clip (2s..6s) via FFmpeg
        exp_res = client.post(
            "/api/v1/clips/exports",
            headers=headers,
            json={
                "project_id": proj["id"],
                "custom_title": "Part 1 Clip",
                "start_sec": 2,
                "end_sec": 6,
            },
        )
        assert exp_res.status_code == 202, exp_res.text
        job = exp_res.json()["data"][0]

        # Poll status after TestClient ran BackgroundTasks
        status_res = client.get(f"/api/v1/clips/exports/{job['id']}")
        assert status_res.status_code == 200
        job_state = status_res.json()["data"]
        assert job_state["status"] == "completed", job_state
        assert job_state["progress_percent"] == 100
        assert job_state["output_file_size_bytes"] > 1000

        # Download actual MP4 file and verify with ffprobe
        dl_res = client.get(f"/api/v1/clips/exports/{job['id']}/download")
        assert dl_res.status_code == 200
        assert "video/mp4" in dl_res.headers["content-type"]
        assert dl_res.content[4:8] == b"ftyp"

        clipped_check = tmp_path / "downloaded_clip.mp4"
        clipped_check.write_bytes(dl_res.content)
        probed = probe_video_file(clipped_check)
        assert 3.5 <= probed["duration_exact"] <= 4.5
        assert probed["video_codec"] == "h264"
        assert probed["has_audio"] is True

        # Verify simulated export failure handles error cleanly instead of returning fake success
        with SessionLocal() as db:
            bad_job = VideoClipExportJob(
                user_id=db.query(VideoClipExportJob).filter(VideoClipExportJob.id == job["id"]).first().user_id,
                project_id=proj["id"],
                title="Out of bounds failure test",
                start_sec=0,
                end_sec=999,
                duration_sec=999,
                status="queued",
                progress_percent=0,
            )
            db.add(bad_job)
            db.commit()
            db.refresh(bad_job)
            bad_job_id = bad_job.id

        run_export_job(bad_job_id)
        fail_res = client.get(f"/api/v1/clips/exports/{bad_job_id}")
        assert fail_res.status_code == 200
        assert fail_res.json()["data"]["status"] == "failed"
        assert "exceeds total video duration" in (fail_res.json()["data"]["error_message"] or "")

        # Verify export expiration & temporary file cleanup
        with SessionLocal() as db:
            db_job = db.query(VideoClipExportJob).filter(VideoClipExportJob.id == job["id"]).first()
            exported_disk_path = Path(db_job.output_file_path)
            assert exported_disk_path.is_file()
            db_job.expires_at = utc_now() - timedelta(minutes=5)
            db.commit()

        cleanup_res = client.post("/api/v1/clips/exports/cleanup", headers=headers)
        assert cleanup_res.status_code == 200
        assert cleanup_res.json()["data"]["cleaned_count"] >= 1
        assert not exported_disk_path.exists()

        # Verify expired clip download returns conflict rather than broken/empty file
        dl_expired = client.get(f"/api/v1/clips/exports/{job['id']}/download")
        assert dl_expired.status_code == 409

        # Deleting project cleans up uploaded source file
        del_res = client.delete(f"/api/v1/clips/projects/{proj['id']}", headers=headers)
        assert del_res.status_code == 200
    finally:
        get_settings.cache_clear()
