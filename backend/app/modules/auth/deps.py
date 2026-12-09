import hmac
from datetime import datetime, timezone
from fastapi import Cookie, Depends, Header, Request
from sqlalchemy.orm import Session
from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import hash_token
from app.models.auth import SessionRecord, User


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def get_session_record(
    sf_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SessionRecord | None:
    if not sf_session:
        return None
    token_hashed = hash_token(sf_session, settings.SECRET_KEY)
    rec = (
        db.query(SessionRecord)
        .filter(
            SessionRecord.token_hash == token_hashed,
            SessionRecord.revoked_at.is_(None),
        )
        .first()
    )
    if not rec:
        return None
    if _ensure_utc(rec.expires_at) <= datetime.now(timezone.utc):
        return None
    return rec


def get_current_user(
    request: Request,
    session_rec: SessionRecord | None = Depends(get_session_record),
    x_csrf_token: str | None = Header(default=None, alias="X-CSRF-Token"),
    db: Session = Depends(get_db),
) -> User:
    if not session_rec:
        raise UnauthorizedError("Authentication required. Please sign in.")

    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        if not x_csrf_token or not hmac.compare_digest(x_csrf_token, session_rec.csrf_token):
            raise ForbiddenError("Invalid or missing CSRF token.")

    user = (
        db.query(User)
        .filter(User.id == session_rec.user_id, User.deleted_at.is_(None))
        .first()
    )
    if not user:
        raise UnauthorizedError("User account is no longer active.")

    request.state.current_session = session_rec
    request.state.current_user = user
    return user


def get_optional_user(
    session_rec: SessionRecord | None = Depends(get_session_record),
    db: Session = Depends(get_db),
) -> User | None:
    if not session_rec:
        return None
    return (
        db.query(User)
        .filter(User.id == session_rec.user_id, User.deleted_at.is_(None))
        .first()
    )
