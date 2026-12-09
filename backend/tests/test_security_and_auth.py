import io
import pyotp


def register_and_login(client, email: str, password: str = "StudyPass123", name: str = "Test Learner"):
    res = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": name,
            "email": email,
            "password": password,
            "preferred_daily_minutes": 60,
        },
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["success"] is True
    return body["data"]["csrf_token"], body["data"]["user"]


def test_health_and_openapi(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json()["data"]["status"] == "healthy"
    openapi = client.get("/api/openapi.json")
    assert openapi.status_code == 200
    assert "STUDYFORGE AI API" in openapi.text


def test_auth_csrf_2fa_and_logout(client):
    csrf, user = register_and_login(client, "alice@example.com", name="Alice Learner")

    # Mutating without CSRF header must fail with 403
    no_csrf = client.patch("/api/v1/users/me", json={"full_name": "Blocked"})
    assert no_csrf.status_code == 403

    # Mutating with valid CSRF succeeds
    ok = client.patch(
        "/api/v1/users/me",
        headers={"X-CSRF-Token": csrf},
        json={"full_name": "Alice Updated", "preferred_daily_minutes": 90},
    )
    assert ok.status_code == 200
    assert ok.json()["data"]["preferred_daily_minutes"] == 90

    # Duplicate registration returns 409
    dup = client.post(
        "/api/v1/auth/register",
        json={"full_name": "Dup", "email": "alice@example.com", "password": "StudyPass123"},
    )
    assert dup.status_code == 409

    # 2FA setup and enable
    setup = client.post("/api/v1/users/me/2fa/setup", headers={"X-CSRF-Token": csrf})
    secret = setup.json()["data"]["secret"]
    code = pyotp.TOTP(secret).now()
    enable = client.post(
        "/api/v1/users/me/2fa/enable",
        headers={"X-CSRF-Token": csrf},
        json={"code": code},
    )
    assert enable.status_code == 200
    assert enable.json()["data"]["totp_enabled"] is True

    # Logout clears session
    out = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf})
    assert out.status_code == 200

    me_after = client.get("/api/v1/auth/me")
    assert me_after.json()["data"]["authenticated"] is False

    # Login without TOTP blocked with 403
    no_totp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "StudyPass123"},
    )
    assert no_totp.status_code == 403

    # Login with valid TOTP succeeds
    with_totp = client.post(
        "/api/v1/auth/login",
        json={
            "email": "alice@example.com",
            "password": "StudyPass123",
            "totp_code": pyotp.TOTP(secret).now(),
        },
    )
    assert with_totp.status_code == 200


def test_ssrf_and_pdf_upload_security(client):
    csrf, _ = register_and_login(client, "sec@example.com")

    for bad_url in [
        "http://127.0.0.1:8000/secret",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
    ]:
        res = client.post(
            "/api/v1/courses/inspect-url",
            headers={"X-CSRF-Token": csrf},
            json={"source_type": "webpage", "url": bad_url},
        )
        assert res.status_code == 422, f"Expected SSRF block for {bad_url}, got {res.status_code}"

    # Fake PDF magic bytes rejected
    fake_pdf = io.BytesIO(b"MZ_THIS_IS_AN_EXE_NOT_A_PDF")
    bad_upload = client.post(
        "/api/v1/courses/inspect-pdf",
        headers={"X-CSRF-Token": csrf},
        files={"file": ("notes.pdf", fake_pdf, "application/pdf")},
    )
    assert bad_upload.status_code == 422
