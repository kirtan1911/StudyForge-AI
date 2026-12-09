import hmac
import httpx
from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, UnauthorizedError
from app.core.http import create_async_http_client
from app.core.rate_limit import rate_limiter
from app.core.responses import api_success
from app.core.security import generate_token, utc_now
from app.models.auth import SessionRecord, User
from app.modules.auth import service
from app.modules.auth.deps import get_current_user, get_optional_user, get_session_record
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    GoogleIdTokenRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("X-Forwarded-For")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


@router.post("/register")
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    ip = _client_ip(request)
    rate_limiter.check(f"register:{ip}", max_requests=15, window_seconds=60)
    data = service.register_user(
        db=db,
        payload=payload,
        response=response,
        settings=settings,
        user_agent=request.headers.get("User-Agent"),
        ip_address=ip,
    )
    res = api_success(data=data, message="Account created successfully", status_code=201)
    for header, val in response.headers.items():
        if header.lower() == "set-cookie":
            res.headers.append("set-cookie", val)
    return res


@router.post("/login")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    ip = _client_ip(request)
    rate_limiter.check(f"login:{ip}:{payload.email.lower()}", max_requests=10, window_seconds=60)
    data = service.login_user(
        db=db,
        payload=payload,
        response=response,
        settings=settings,
        user_agent=request.headers.get("User-Agent"),
        ip_address=ip,
    )
    res = api_success(data=data, message="Signed in successfully")
    for header, val in response.headers.items():
        if header.lower() == "set-cookie":
            res.headers.append("set-cookie", val)
    return res


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    session_rec: SessionRecord | None = Depends(get_session_record),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if session_rec:
        session_rec.revoked_at = utc_now()
        db.commit()
    service.clear_auth_cookies(response)
    res = api_success(data=None, message="Signed out successfully")
    for header, val in response.headers.items():
        if header.lower() == "set-cookie":
            res.headers.append("set-cookie", val)
    return res


@router.get("/me")
def me(
    user: User | None = Depends(get_optional_user),
    session_rec: SessionRecord | None = Depends(get_session_record),
):
    if not user or not session_rec:
        return api_success(data={"authenticated": False, "user": None}, message="Not authenticated")
    return api_success(
        data={
            "authenticated": True,
            "user": service.serialize_user(user),
            "csrf_token": session_rec.csrf_token,
        },
        message="Session active",
    )


@router.post("/verify-email")
def verify_email(
    payload: VerifyEmailRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    data = service.verify_email_token(db, payload.token, settings)
    return api_success(data=data, message="Email verified successfully")


@router.post("/forgot-password")
def forgot_password(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    rate_limiter.check(f"forgot:{_client_ip(request)}", max_requests=5, window_seconds=60)
    data = service.create_password_reset(db, payload.email, settings)
    return api_success(
        data=data,
        message="If an account matches that email, a password reset link has been issued.",
    )


@router.post("/reset-password")
def reset_password(
    payload: ResetPasswordRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    service.reset_password_with_token(db, payload.token, payload.new_password, settings)
    return api_success(data=None, message="Password updated successfully. Please sign in.")


@router.get("/oauth/providers")
def oauth_providers(settings: Settings = Depends(get_settings)):
    return api_success(
        data=service.get_oauth_providers_status(settings),
        message="OAuth provider availability",
    )


@router.post("/oauth/google/id-token")
async def google_id_token(
    payload: GoogleIdTokenRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    data = await service.verify_google_id_token_and_login(
        db=db,
        id_token=payload.id_token,
        response=response,
        settings=settings,
        user_agent=request.headers.get("User-Agent"),
        ip_address=_client_ip(request),
    )
    res = api_success(data=data, message="Signed in with Google")
    for header, val in response.headers.items():
        if header.lower() == "set-cookie":
            res.headers.append("set-cookie", val)
    return res


@router.get("/oauth/{provider}/start")
def oauth_start(provider: str, settings: Settings = Depends(get_settings)):
    state = generate_token(24)
    url = service.build_oauth_authorize_url(provider, state, settings)
    redirect = RedirectResponse(url=url, status_code=302)
    redirect.set_cookie(
        key="sf_oauth_state",
        value=state,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=600,
        path="/",
    )
    return redirect


@router.get("/oauth/{provider}/callback")
async def oauth_callback(
    provider: str,
    code: str,
    state: str,
    request: Request,
    sf_oauth_state: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if not sf_oauth_state or not hmac.compare_digest(state, sf_oauth_state):
        raise UnauthorizedError("Invalid OAuth state parameter.")

    callback_uri = f"{settings.BACKEND_URL}/api/v1/auth/oauth/{provider}/callback"
    try:
        async with create_async_http_client(timeout=15.0) as client:
            if provider == "google":
                token_res = await client.post(
                    "https://oauth2.googleapis.com/token",
                    data={
                        "client_id": settings.GOOGLE_CLIENT_ID,
                        "client_secret": settings.GOOGLE_CLIENT_SECRET,
                        "code": code,
                        "grant_type": "authorization_code",
                        "redirect_uri": callback_uri,
                    },
                )
                if token_res.status_code != 200:
                    raise AppError("Google OAuth token exchange failed", code="OAUTH_FAILED", status_code=400)
                access_token = token_res.json().get("access_token")
                profile_res = await client.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                profile = profile_res.json()
                user = service._upsert_oauth_user(
                    db,
                    "google",
                    profile["sub"],
                    profile["email"].lower(),
                    profile.get("name") or "Learner",
                    profile.get("picture"),
                )
            elif provider == "github":
                token_res = await client.post(
                    "https://github.com/login/oauth/access_token",
                    headers={"Accept": "application/json"},
                    data={
                        "client_id": settings.GITHUB_CLIENT_ID,
                        "client_secret": settings.GITHUB_CLIENT_SECRET,
                        "code": code,
                        "redirect_uri": callback_uri,
                    },
                )
                access_token = token_res.json().get("access_token")
                if not access_token:
                    raise AppError("GitHub OAuth token exchange failed", code="OAUTH_FAILED", status_code=400)
                gh_headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
                profile = (await client.get("https://api.github.com/user", headers=gh_headers)).json()
                emails = (await client.get("https://api.github.com/user/emails", headers=gh_headers)).json()
                primary_email = next((e["email"] for e in emails if e.get("primary")), None) or profile.get("email")
                if not primary_email:
                    raise AppError("GitHub account has no accessible email", code="OAUTH_FAILED", status_code=400)
                user = service._upsert_oauth_user(
                    db,
                    "github",
                    str(profile["id"]),
                    primary_email.lower(),
                    profile.get("name") or profile.get("login") or "GitHub Learner",
                    profile.get("avatar_url"),
                )
            else:
                raise AppError("Unsupported OAuth callback provider", code="OAUTH_FAILED", status_code=400)
    except httpx.HTTPError as exc:
        raise AppError(
            f"{provider.title()} OAuth connection failed. Please try again.",
            code="OAUTH_FAILED",
            status_code=502,
        ) from exc

    redirect = RedirectResponse(url=f"{settings.FRONTEND_URL}/dashboard", status_code=302)
    service.create_user_session(
        db, user, redirect, settings, request.headers.get("User-Agent"), _client_ip(request)
    )
    redirect.delete_cookie("sf_oauth_state", path="/")
    return redirect
