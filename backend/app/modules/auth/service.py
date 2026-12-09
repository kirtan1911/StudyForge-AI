from datetime import datetime, timezone
from urllib.parse import urlencode
import httpx
import pyotp
from fastapi import Response
from sqlalchemy.orm import Session
from app.core.config import Settings
from app.core.exceptions import (
    AppError,
    ConflictError,
    UnauthorizedError,
    ValidationAppError,
)
from app.core.http import create_async_http_client
from app.core.security import (
    expires_in_hours,
    generate_token,
    hash_password,
    hash_token,
    utc_now,
    verify_password,
)
from app.models.auth import AuthToken, OAuthAccount, SessionRecord, User
from app.modules.auth.schemas import LoginRequest, RegisterRequest


def serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "avatar_url": user.avatar_url,
        "role": user.role,
        "is_verified": user.is_verified,
        "totp_enabled": user.totp_enabled,
        "preferred_daily_minutes": user.preferred_daily_minutes,
        "preferred_language": user.preferred_language,
        "theme_preference": user.theme_preference,
        "created_at": user.created_at.isoformat(),
    }


def _set_auth_cookies(
    response: Response,
    raw_session_token: str,
    csrf_token: str,
    settings: Settings,
) -> None:
    max_age = settings.SESSION_EXPIRE_HOURS * 3600
    response.set_cookie(
        key="sf_session",
        value=raw_session_token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=max_age,
        path="/",
    )
    response.set_cookie(
        key="sf_csrf",
        value=csrf_token,
        httponly=False,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=max_age,
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    response.delete_cookie("sf_session", path="/")
    response.delete_cookie("sf_csrf", path="/")


def create_user_session(
    db: Session,
    user: User,
    response: Response,
    settings: Settings,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> str:
    raw_token = generate_token(32)
    csrf_token = generate_token(24)
    session_rec = SessionRecord(
        user_id=user.id,
        token_hash=hash_token(raw_token, settings.SECRET_KEY),
        csrf_token=csrf_token,
        user_agent=(user_agent or "")[:500] or None,
        ip_address=(ip_address or "")[:64] or None,
        expires_at=expires_in_hours(settings.SESSION_EXPIRE_HOURS),
    )
    db.add(session_rec)
    db.commit()
    _set_auth_cookies(response, raw_token, csrf_token, settings)
    return csrf_token


def register_user(
    db: Session,
    payload: RegisterRequest,
    response: Response,
    settings: Settings,
    user_agent: str | None,
    ip_address: str | None,
) -> dict:
    email_norm = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing:
        raise ConflictError("An account with this email already exists.")

    user = User(
        email=email_norm,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
        preferred_daily_minutes=payload.preferred_daily_minutes,
        is_verified=False,
    )
    db.add(user)
    db.flush()

    raw_verify_token = generate_token(24)
    db.add(
        AuthToken(
            user_id=user.id,
            token_hash=hash_token(raw_verify_token, settings.SECRET_KEY),
            purpose="verify_email",
            expires_at=expires_in_hours(24),
        )
    )
    db.commit()
    db.refresh(user)

    csrf_token = create_user_session(db, user, response, settings, user_agent, ip_address)
    result = {
        "user": serialize_user(user),
        "csrf_token": csrf_token,
    }
    if settings.APP_ENV == "development":
        result["dev_verification_token"] = raw_verify_token
    return result


def login_user(
    db: Session,
    payload: LoginRequest,
    response: Response,
    settings: Settings,
    user_agent: str | None,
    ip_address: str | None,
) -> dict:
    email_norm = payload.email.strip().lower()
    user = (
        db.query(User)
        .filter(User.email == email_norm, User.deleted_at.is_(None))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password.")

    if user.totp_enabled:
        if not payload.totp_code:
            raise AppError(
                message="Two-factor authentication code required.",
                code="TOTP_REQUIRED",
                status_code=403,
            )
        totp = pyotp.TOTP(user.totp_secret or "")
        if not totp.verify(payload.totp_code.strip(), valid_window=1):
            raise UnauthorizedError("Invalid two-factor authentication code.")

    csrf_token = create_user_session(db, user, response, settings, user_agent, ip_address)
    return {"user": serialize_user(user), "csrf_token": csrf_token}


def verify_email_token(db: Session, raw_token: str, settings: Settings) -> dict:
    token_hashed = hash_token(raw_token, settings.SECRET_KEY)
    rec = (
        db.query(AuthToken)
        .filter(
            AuthToken.token_hash == token_hashed,
            AuthToken.purpose == "verify_email",
            AuthToken.used_at.is_(None),
        )
        .first()
    )
    if not rec:
        raise ValidationAppError("Invalid or expired verification token.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp <= utc_now():
        raise ValidationAppError("Verification token has expired.")

    user = db.query(User).filter(User.id == rec.user_id, User.deleted_at.is_(None)).first()
    if not user:
        raise ValidationAppError("User account not found.")

    user.is_verified = True
    rec.used_at = utc_now()
    db.commit()
    return {"user": serialize_user(user)}


def create_password_reset(db: Session, email: str, settings: Settings) -> dict:
    email_norm = email.strip().lower()
    user = db.query(User).filter(User.email == email_norm, User.deleted_at.is_(None)).first()
    payload: dict = {"sent": True}
    if user:
        raw_token = generate_token(24)
        db.add(
            AuthToken(
                user_id=user.id,
                token_hash=hash_token(raw_token, settings.SECRET_KEY),
                purpose="reset_password",
                expires_at=expires_in_hours(2),
            )
        )
        db.commit()
        if settings.APP_ENV == "development":
            payload["dev_reset_token"] = raw_token
    return payload


def reset_password_with_token(
    db: Session,
    raw_token: str,
    new_password: str,
    settings: Settings,
) -> None:
    token_hashed = hash_token(raw_token, settings.SECRET_KEY)
    rec = (
        db.query(AuthToken)
        .filter(
            AuthToken.token_hash == token_hashed,
            AuthToken.purpose == "reset_password",
            AuthToken.used_at.is_(None),
        )
        .first()
    )
    if not rec:
        raise ValidationAppError("Invalid or expired password reset token.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp <= utc_now():
        raise ValidationAppError("Password reset token has expired.")

    user = db.query(User).filter(User.id == rec.user_id, User.deleted_at.is_(None)).first()
    if not user:
        raise ValidationAppError("User account not found.")

    user.password_hash = hash_password(new_password)
    rec.used_at = utc_now()
    # Revoke active sessions on password reset
    db.query(SessionRecord).filter(
        SessionRecord.user_id == user.id,
        SessionRecord.revoked_at.is_(None),
    ).update({"revoked_at": utc_now()})
    db.commit()


def get_oauth_providers_status(settings: Settings) -> dict:
    return {
        "google": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
        "github": bool(settings.GITHUB_CLIENT_ID and settings.GITHUB_CLIENT_SECRET),
        "x": bool(settings.X_CLIENT_ID and settings.X_CLIENT_SECRET),
    }


def build_oauth_authorize_url(provider: str, state: str, settings: Settings) -> str:
    callback = f"{settings.BACKEND_URL}/api/v1/auth/oauth/{provider}/callback"
    if provider == "google":
        if not settings.GOOGLE_CLIENT_ID:
            raise AppError("Google OAuth is not configured on this server.", code="OAUTH_UNCONFIGURED", status_code=503)
        params = urlencode({
            "client_id": settings.GOOGLE_CLIENT_ID,
            "redirect_uri": callback,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "offline",
            "prompt": "select_account",
        })
        return f"https://accounts.google.com/o/oauth2/v2/auth?{params}"
    if provider == "github":
        if not settings.GITHUB_CLIENT_ID:
            raise AppError("GitHub OAuth is not configured on this server.", code="OAUTH_UNCONFIGURED", status_code=503)
        params = urlencode({
            "client_id": settings.GITHUB_CLIENT_ID,
            "redirect_uri": callback,
            "scope": "read:user user:email",
            "state": state,
        })
        return f"https://github.com/login/oauth/authorize?{params}"
    if provider == "x":
        if not settings.X_CLIENT_ID:
            raise AppError("X OAuth is not configured on this server.", code="OAUTH_UNCONFIGURED", status_code=503)
        params = urlencode({
            "client_id": settings.X_CLIENT_ID,
            "redirect_uri": callback,
            "response_type": "code",
            "scope": "users.read tweet.read",
            "state": state,
            "code_challenge": state,
            "code_challenge_method": "plain",
        })
        return f"https://twitter.com/i/oauth2/authorize?{params}"
    raise ValidationAppError("Unsupported OAuth provider.")


async def verify_google_id_token_and_login(
    db: Session,
    id_token: str,
    response: Response,
    settings: Settings,
    user_agent: str | None,
    ip_address: str | None,
) -> dict:
    if not settings.GOOGLE_CLIENT_ID:
        raise AppError("Google OAuth is not configured on this server.", code="OAUTH_UNCONFIGURED", status_code=503)

    async with create_async_http_client(timeout=10.0) as client:
        res = await client.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"id_token": id_token},
        )
    if res.status_code != 200:
        raise UnauthorizedError("Invalid Google ID token.")
    data = res.json()
    if data.get("aud") != settings.GOOGLE_CLIENT_ID:
        raise UnauthorizedError("Google token audience mismatch.")
    email = (data.get("email") or "").strip().lower()
    sub = data.get("sub")
    if not email or not sub:
        raise UnauthorizedError("Google account email could not be verified.")

    user = _upsert_oauth_user(
        db=db,
        provider="google",
        provider_account_id=sub,
        email=email,
        full_name=data.get("name") or email.split("@")[0],
        avatar_url=data.get("picture"),
    )
    csrf_token = create_user_session(db, user, response, settings, user_agent, ip_address)
    return {"user": serialize_user(user), "csrf_token": csrf_token}


def _upsert_oauth_user(
    db: Session,
    provider: str,
    provider_account_id: str,
    email: str,
    full_name: str,
    avatar_url: str | None,
) -> User:
    acct = (
        db.query(OAuthAccount)
        .filter(
            OAuthAccount.provider == provider,
            OAuthAccount.provider_account_id == provider_account_id,
        )
        .first()
    )
    if acct:
        user = db.query(User).filter(User.id == acct.user_id, User.deleted_at.is_(None)).first()
        if user:
            return user

    user = db.query(User).filter(User.email == email, User.deleted_at.is_(None)).first()
    if not user:
        user = User(
            email=email,
            full_name=full_name[:120],
            avatar_url=avatar_url,
            is_verified=True,
        )
        db.add(user)
        db.flush()

    db.add(
        OAuthAccount(
            user_id=user.id,
            provider=provider,
            provider_account_id=provider_account_id,
            email=email,
        )
    )
    db.commit()
    db.refresh(user)
    return user
