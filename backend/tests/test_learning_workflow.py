from tests.test_security_and_auth import register_and_login


def test_full_learning_workflow_and_authorization(client):
    csrf, _ = register_and_login(client, "learner@example.com", name="Course Builder")

    # New user dashboard should show empty state (never fake stats)
    dash_empty = client.get("/api/v1/dashboard/overview")
    assert dash_empty.status_code == 200
    assert dash_empty.json()["data"]["is_new_learner"] is True
    assert dash_empty.json()["data"]["stats"]["active_courses"] == 0

    # Generate a course with educational text (uses real 13-stage pipeline)
    gen_res = client.post(
        "/api/v1/courses/generate",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "idem-course-1"},
        json={
            "source_type": "text",
            "title": "Python Async Programming",
            "description": "Learn asyncio, event loops, coroutines, and tasks.",
            "difficulty": "intermediate",
            "language": "English",
            "learning_goal": "Write concurrent Python services with asyncio",
            "daily_study_minutes": 60,
            "preferred_style": "practical",
            "num_lessons": 4,
            "quiz_difficulty": "intermediate",
            "raw_text": (
                "Asyncio is a library to write concurrent code using the async and await syntax. "
                "An Event Loop schedules coroutines and handles non-blocking I/O operations efficiently. "
                "Tasks wrap coroutines to run concurrently on the event loop. "
                "Semaphores and Locks coordinate shared async state safely."
            ),
        },
    )
    assert gen_res.status_code == 202, gen_res.text
    job_id = gen_res.json()["data"]["id"]

    # Idempotency check returns same job
    gen_dup = client.post(
        "/api/v1/courses/generate",
        headers={"X-CSRF-Token": csrf, "Idempotency-Key": "idem-course-1"},
        json={
            "source_type": "text",
            "title": "Python Async Programming",
            "raw_text": "Asyncio is a library to write concurrent code using the async and await syntax.",
        },
    )
    assert gen_dup.json()["data"]["id"] == job_id

    job_status = client.get(f"/api/v1/courses/jobs/{job_id}").json()["data"]
    assert job_status["status"] == "completed"
    course_id = job_status["course_id"]
    assert course_id is not None

    # Fetch course detail & placement test
    course = client.get(f"/api/v1/courses/{course_id}").json()["data"]
    assert course["total_lessons"] >= 2
    first_lesson = course["modules"][0]["lessons"][0]
    lesson_id = first_lesson["id"]

    pt = client.get(f"/api/v1/placement-tests/course/{course_id}").json()["data"]
    assert len(pt["questions"]) >= 1
    pt_answers = {q["id"]: 0 for q in pt["questions"]}
    pt_submit = client.post(
        f"/api/v1/placement-tests/{pt['id']}/submit",
        headers={"X-CSRF-Token": csrf},
        json={"answers": pt_answers},
    )
    assert pt_submit.status_code == 200
    assert pt_submit.json()["data"]["score_percent"] == 100.0

    # Open lesson, create note, complete lesson
    lesson_res = client.get(f"/api/v1/lessons/{lesson_id}").json()["data"]
    quiz_id = lesson_res["quiz_id"]

    note_res = client.post(
        "/api/v1/notes",
        headers={"X-CSRF-Token": csrf},
        json={
            "course_id": course_id,
            "lesson_id": lesson_id,
            "note_type": "personal",
            "title": "My Asyncio Takeaway",
            "content": "Event loops run coroutines without blocking threads.",
            "is_pinned": True,
        },
    )
    assert note_res.status_code == 201

    prog_res = client.post(
        f"/api/v1/lessons/{lesson_id}/progress",
        headers={"X-CSRF-Token": csrf},
        json={"status": "completed", "progress_percent": 100, "study_seconds": 600},
    )
    assert prog_res.status_code == 200

    # Fetch quiz — must NOT leak correct_answer
    quiz_data = client.get(f"/api/v1/quizzes/lesson/{lesson_id}").json()["data"]
    for q in quiz_data["questions"]:
        assert "correct_answer" not in q

    quiz_answers = {}
    for q in quiz_data["questions"]:
        if q["question_type"] == "mcq":
            quiz_answers[q["id"]] = q["options"][0]
        elif q["question_type"] == "true_false":
            quiz_answers[q["id"]] = "True"
        else:
            quiz_answers[q["id"]] = "Asyncio and Event Loop allow concurrent non-blocking execution."

    quiz_sub = client.post(
        f"/api/v1/quizzes/{quiz_id}/submit",
        headers={"X-CSRF-Token": csrf},
        json={"answers": quiz_answers, "duration_seconds": 120},
    )
    assert quiz_sub.status_code == 200
    assert quiz_sub.json()["data"]["score_percent"] >= 60.0

    # Ask RAG AI tutor
    tutor_res = client.post(
        "/api/v1/tutor/ask",
        headers={"X-CSRF-Token": csrf},
        json={
            "course_id": course_id,
            "lesson_id": lesson_id,
            "message": "How does an event loop work?",
        },
    )
    assert tutor_res.status_code == 200
    assert len(tutor_res.json()["data"]["message"]["citations"]) >= 1

    # Generate daily study plan & check overwrite confirmation guard
    plan_res = client.post(
        "/api/v1/planner/generate",
        headers={"X-CSRF-Token": csrf},
        json={
            "course_id": course_id,
            "title": "Async Sprint",
            "daily_minutes": 60,
            "preferred_days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
            "confirm_overwrite": False,
        },
    )
    assert plan_res.status_code == 201

    plan_overwrite_blocked = client.post(
        "/api/v1/planner/generate",
        headers={"X-CSRF-Token": csrf},
        json={"course_id": course_id, "daily_minutes": 30, "confirm_overwrite": False},
    )
    assert plan_overwrite_blocked.status_code == 409

    # Spaced repetition review
    reviews = client.get("/api/v1/reviews?due_only=true").json()["data"]
    assert reviews["due_count"] >= 1
    card_id = reviews["cards"][0]["id"]
    rev_sub = client.post(
        f"/api/v1/reviews/{card_id}/review",
        headers={"X-CSRF-Token": csrf},
        json={"quality_rating": 5},
    )
    assert rev_sub.status_code == 200
    assert rev_sub.json()["data"]["interval_days"] >= 1

    # Community publish & cross-user join + isolation
    pub = client.post(
        f"/api/v1/community/publish/{course_id}",
        headers={"X-CSRF-Token": csrf},
        json={"category": "Python", "tags": ["asyncio", "concurrency"]},
    )
    assert pub.status_code == 200
    comm_id = pub.json()["data"]["community_id"]

    # Second user cannot access User 1's private notes or delete User 1's course
    csrf_b, _ = register_and_login(client, "bob@example.com", name="Bob")
    forbidden_course = client.delete(
        f"/api/v1/courses/{course_id}",
        headers={"X-CSRF-Token": csrf_b},
    )
    assert forbidden_course.status_code == 403

    # User 2 can browse and join public community course
    join_res = client.post(
        f"/api/v1/community/courses/{comm_id}/join",
        headers={"X-CSRF-Token": csrf_b},
    )
    assert join_res.status_code == 201
    assert join_res.json()["data"]["course_id"] != course_id
