from typing import Literal
import pyotp
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, Field, field_validator
import re
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.exceptions import NotFoundError, UnauthorizedError, ValidationAppError
from app.core.responses import api_success
from app.core.security import hash_password, utc_now, verify_password
from app.models.auth import SessionRecord, User
from app.modules.auth.deps import get_current_user
from app.modules.auth.service import clear_auth_cookies, serialize_user

router = APIRouter(prefix="/users", tags=["Users"])


class UpdateProfileRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    preferred_daily_minutes: Literal[30, 60, 90, 120] | None = None
    preferred_language: str | None = Field(default=None, min_length=2, max_length=32)
    theme_preference: Literal["system", "light", "dark"] | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def strong_pw(cls, v: str) -> str:
        if not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password must include at least one letter and one number.")
        return v


class TOTPCodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=10)


@router.get("/me")
def get_profile(user: User = Depends(get_current_user)):
    return api_success(data=serialize_user(user), message="Profile loaded")


@router.patch("/me")
def update_profile(
    payload: UpdateProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.full_name is not None:
        user.full_name = " ".join(payload.full_name.strip().split())
    if payload.preferred_daily_minutes is not None:
        user.preferred_daily_minutes = payload.preferred_daily_minutes
    if payload.preferred_language is not None:
        user.preferred_language = payload.preferred_language.strip()
    if payload.theme_preference is not None:
        user.theme_preference = payload.theme_preference
    db.commit()
    db.refresh(user)
    return api_success(data=serialize_user(user), message="Profile updated")


@router.post("/me/change-password")
def change_password(
    payload: ChangePasswordRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.password_hash and not verify_password(payload.current_password, user.password_hash):
        raise UnauthorizedError("Current password is incorrect.")
    user.password_hash = hash_password(payload.new_password)
    db.commit()
    return api_success(data=None, message="Password changed successfully")


@router.post("/me/2fa/setup")
def setup_2fa(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    secret = pyotp.random_base32()
    user.totp_secret = secret
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="STUDYFORGE AI")
    return api_success(
        data={"secret": secret, "otpauth_uri": uri},
        message="Scan or enter the secret key in your authenticator app, then verify to enable 2FA.",
    )


@router.post("/me/2fa/enable")
def enable_2fa(
    payload: TOTPCodeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not user.totp_secret:
        raise ValidationAppError("Run 2FA setup first.")
    if not pyotp.TOTP(user.totp_secret).verify(payload.code.strip(), valid_window=1):
        raise ValidationAppError("Invalid authenticator code.")
    user.totp_enabled = True
    db.commit()
    return api_success(data={"totp_enabled": True}, message="Two-factor authentication enabled")


@router.post("/me/2fa/disable")
def disable_2fa(
    payload: TOTPCodeRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if not user.totp_enabled or not user.totp_secret:
        raise ValidationAppError("Two-factor authentication is not enabled.")
    if not pyotp.TOTP(user.totp_secret).verify(payload.code.strip(), valid_window=1):
        raise ValidationAppError("Invalid authenticator code.")
    user.totp_enabled = False
    user.totp_secret = None
    db.commit()
    return api_success(data={"totp_enabled": False}, message="Two-factor authentication disabled")


@router.get("/me/sessions")
def list_sessions(
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    current = getattr(request.state, "current_session", None)
    rows = (
        db.query(SessionRecord)
        .filter(SessionRecord.user_id == user.id, SessionRecord.revoked_at.is_(None))
        .order_by(SessionRecord.created_at.desc())
        .all()
    )
    items = [
        {
            "id": s.id,
            "user_agent": s.user_agent,
            "ip_address": s.ip_address,
            "expires_at": s.expires_at.isoformat(),
            "created_at": s.created_at.isoformat(),
            "is_current": bool(current and current.id == s.id),
        }
        for s in rows
    ]
    return api_success(data=items, message="Active sessions fetched")


@router.delete("/me/sessions/{session_id}")
def revoke_session(
    session_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = (
        db.query(SessionRecord)
        .filter(
            SessionRecord.id == session_id,
            SessionRecord.user_id == user.id,
            SessionRecord.revoked_at.is_(None),
        )
        .first()
    )
    if not rec:
        raise NotFoundError("Session not found")
    rec.revoked_at = utc_now()
    db.commit()
    return api_success(data=None, message="Session revoked")


@router.delete("/me")
def delete_account(
    response: Response,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    now = utc_now()
    user.deleted_at = now
    db.query(SessionRecord).filter(
        SessionRecord.user_id == user.id, SessionRecord.revoked_at.is_(None)
    ).update({"revoked_at": now})
    db.commit()
    clear_auth_cookies(response)
    res = api_success(data=None, message="Account deleted")
    for header, val in response.headers.items():
        if header.lower() == "set-cookie":
            res.headers.append("set-cookie", val)
    return res
