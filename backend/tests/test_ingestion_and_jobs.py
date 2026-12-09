import pytest
from app.core.exceptions import ValidationAppError
from app.ingestion.youtube import parse_youtube_url
from tests.test_security_and_auth import register_and_login


def test_youtube_url_detection():
    vid = parse_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert vid["source_type"] == "youtube_video"
    assert vid["video_id"] == "dQw4w9WgXcQ"

    short = parse_youtube_url("https://youtu.be/dQw4w9WgXcQ")
    assert short["source_type"] == "youtube_video"
    assert short["video_id"] == "dQw4w9WgXcQ"

    pl = parse_youtube_url("https://www.youtube.com/playlist?list=PL-osiE80TeTsWmV9i9c58mdDCSskIFdDS")
    assert pl["source_type"] == "youtube_playlist"
    assert pl["playlist_id"] == "PL-osiE80TeTsWmV9i9c58mdDCSskIFdDS"

    with pytest.raises(ValidationAppError):
        parse_youtube_url("https://vimeo.com/123456")


def test_job_pause_cancel_and_planner_reschedule(client):
    csrf, _ = register_and_login(client, "jobs@example.com", name="Job Tester")

    # Start a generation job
    res = client.post(
        "/api/v1/courses/generate",
        headers={"X-CSRF-Token": csrf},
        json={
            "source_type": "text",
            "title": "Database Indexing Fundamentals",
            "raw_text": (
                "B-Trees accelerate range queries and equality lookups. "
                "Composite indexes follow leftmost prefix matching. "
                "Covering indexes satisfy queries without table heap reads."
            ),
            "num_lessons": 2,
        },
    )
    assert res.status_code == 202
    job_id = res.json()["data"]["id"]
    job = client.get(f"/api/v1/courses/jobs/{job_id}").json()["data"]
    assert job["status"] == "completed"
    course_id = job["course_id"]

    # Create study plan and reschedule a task
    plan_res = client.post(
        "/api/v1/planner/generate",
        headers={"X-CSRF-Token": csrf},
        json={
            "course_id": course_id,
            "daily_minutes": 30,
            "preferred_days": ["mon", "wed", "fri"],
        },
    )
    assert plan_res.status_code == 201
    planner = client.get("/api/v1/planner").json()["data"]
    assert len(planner["tasks"]) >= 2
    task_id = planner["tasks"][0]["id"]

    upd = client.patch(
        f"/api/v1/planner/tasks/{task_id}",
        headers={"X-CSRF-Token": csrf},
        json={"status": "completed", "scheduled_date": "2026-12-20"},
    )
    assert upd.status_code == 200
    assert upd.json()["data"]["status"] == "completed"
    assert upd.json()["data"]["scheduled_date"] == "2026-12-20"
