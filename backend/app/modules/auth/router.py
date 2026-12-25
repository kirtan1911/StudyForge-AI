import logging
from urllib.parse import urlencode
import httpx
from fastapi import APIRouter, Cookie, Depends, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import AppError, UnauthorizedError
from app.core.http import create_async_http_client
from app.core.rate_limit import rate_limiter
from app.core.responses import api_success
from app.core.security import utc_now
from app.models.auth import SessionRecord, User
from app.modules.auth import service
from app.modules.auth.deps import get_current_user, get_optional_user, get_session_record
from app.modules.auth.oauth_store import oauth_store
from app.modules.auth.schemas import (
    ForgotPasswordRequest,
    GoogleIdTokenRequest,
    LoginRequest,
    RegisterRequest,
    ResetPasswordRequest,
    VerifyEmailRequest,
)

logger = logging.getLogger("studyforge.oauth")
router = APIRouter(prefix="/auth", tags=["Authentication"])


class OAuthExchangeRequest(BaseModel):
    code: str = Field(min_length=16, max_length=256)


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


def _login_error_redirect(settings: Settings, message: str) -> RedirectResponse:
    qs = urlencode({"oauth_error": message})
    return RedirectResponse(url=f"{settings.FRONTEND_URL}/login?{qs}", status_code=302)


@router.get("/oauth/{provider}/start")
def oauth_start(provider: str, settings: Settings = Depends(get_settings)):
    state = oauth_store.issue_state(provider, settings.SECRET_KEY)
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


@router.post("/oauth/exchange")
def oauth_exchange(
    payload: OAuthExchangeRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    user_id = oauth_store.consume_exchange_code(payload.code)
    if not user_id:
        raise UnauthorizedError("OAuth login session expired. Please sign in again.")
    user = db.query(User).filter(User.id == user_id, User.deleted_at.is_(None)).first()
    if not user:
        raise UnauthorizedError("User account not found.")

    csrf_token = service.create_user_session(
        db, user, response, settings, request.headers.get("User-Agent"), _client_ip(request)
    )
    res = api_success(
        data={"user": service.serialize_user(user), "csrf_token": csrf_token},
        message="Signed in successfully",
    )
    for header, val in response.headers.items():
        if header.lower() == "set-cookie":
            res.headers.append("set-cookie", val)
    return res


@router.get("/oauth/{provider}/callback")
async def oauth_callback(
    provider: str,
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    sf_oauth_state: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    if error:
        return _login_error_redirect(settings, f"{provider.title()} sign-in was canceled ({error}).")
    if not code or not state:
        return _login_error_redirect(settings, "Missing OAuth authorization code or state.")

    if not oauth_store.verify_and_consume_state(provider, state, settings.SECRET_KEY, sf_oauth_state):
        logger.warning("OAuth state validation failed provider=%s has_cookie=%s", provider, bool(sf_oauth_state))
        return _login_error_redirect(settings, "OAuth sign-in expired or invalid state. Please try again.")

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
                    logger.warning("Google token exchange failed status=%s body=%s", token_res.status_code, token_res.text[:300])
                    return _login_error_redirect(settings, "Google OAuth token exchange failed. Check redirect URI & client secret.")
                access_token = token_res.json().get("access_token")
                if not access_token:
                    return _login_error_redirect(settings, "Google did not return an access token.")
                profile_res = await client.get(
                    "https://www.googleapis.com/oauth2/v3/userinfo",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
                if profile_res.status_code != 200:
                    return _login_error_redirect(settings, "Could not fetch Google profile.")
                profile = profile_res.json()
                email = (profile.get("email") or "").strip().lower()
                sub = profile.get("sub")
                if not email or not sub:
                    return _login_error_redirect(settings, "Google account email is unavailable.")
                user = service._upsert_oauth_user(
                    db,
                    "google",
                    sub,
                    email,
                    profile.get("name") or email.split("@")[0],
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
                token_json = token_res.json()
                access_token = token_json.get("access_token")
                if not access_token:
                    logger.warning("GitHub token exchange failed body=%s", token_res.text[:300])
                    return _login_error_redirect(settings, "GitHub OAuth token exchange failed.")
                gh_headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/json"}
                profile = (await client.get("https://api.github.com/user", headers=gh_headers)).json()
                emails_raw = (await client.get("https://api.github.com/user/emails", headers=gh_headers)).json()
                emails = emails_raw if isinstance(emails_raw, list) else []
                primary_email = next((e.get("email") for e in emails if e.get("primary")), None) or profile.get("email")
                if not primary_email:
                    return _login_error_redirect(settings, "GitHub account has no accessible email address.")
                user = service._upsert_oauth_user(
                    db,
                    "github",
                    str(profile["id"]),
                    primary_email.lower(),
                    profile.get("name") or profile.get("login") or "GitHub Learner",
                    profile.get("avatar_url"),
                )
            else:
                return _login_error_redirect(settings, "Unsupported OAuth provider.")
    except httpx.HTTPError as exc:
        logger.exception("OAuth network error provider=%s", provider)
        return _login_error_redirect(settings, f"{provider.title()} OAuth connection failed. Please try again.")

    exchange_code = oauth_store.issue_exchange_code(user.id)
    redirect_qs = urlencode({"oauth_code": exchange_code})
    redirect = RedirectResponse(url=f"{settings.FRONTEND_URL}/login?{redirect_qs}", status_code=302)
    redirect.delete_cookie("sf_oauth_state", path="/")
    return redirect
