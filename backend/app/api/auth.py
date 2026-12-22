"""Sign in, password setup and reset, change password."""
import time
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import EmailToken, User, utcnow
from ..security import create_access_token, hash_password, hash_token, new_email_token, verify_password
from ..services import emailer
from .deps import current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])

# Very small brake on password guessing: 8 failures per 10 minutes per address and email.
_failures: dict[str, list[float]] = {}


def _blocked(key: str) -> bool:
    now = time.time()
    recent = [t for t in _failures.get(key, []) if now - t < 600]
    _failures[key] = recent
    return len(recent) >= 8


def _fail(key: str) -> None:
    _failures.setdefault(key, []).append(time.time())


class LoginIn(BaseModel):
    email: str = Field(max_length=255)
    password: str = Field(max_length=256)


class ForgotIn(BaseModel):
    email: str = Field(max_length=255)


class SetPasswordIn(BaseModel):
    token: str
    password: str = Field(min_length=8, max_length=128)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


def user_out(u: User) -> dict:
    return {"id": u.id, "email": u.email, "name": u.name, "is_admin": u.is_admin}


async def issue_link(db: Session, user: User, purpose: str) -> bool:
    """Creates a one-time token and emails the link. Older unused tokens stop working."""
    for old in db.scalars(select(EmailToken).where(EmailToken.user_id == user.id, EmailToken.used_at.is_(None))):
        old.used_at = utcnow()
    raw, hashed = new_email_token()
    hours = 24 if purpose == "setup" else 1
    db.add(EmailToken(user_id=user.id, token_hash=hashed, purpose=purpose, expires_at=utcnow() + timedelta(hours=hours)))
    db.commit()
    link = f"{get_settings().app_url.rstrip('/')}/set-password?token={raw}"
    subject, body = (emailer.setup_email if purpose == "setup" else emailer.reset_email)(user.name, link)
    return await emailer.send_email(user.email, subject, body)


@router.post("/login")
async def login(data: LoginIn, request: Request, db: Session = Depends(get_db)):
    email = data.email.strip().lower()
    key =f"{request.client.host if request.client else '-'}|{email}"
    if _blocked(key):
        raise HTTPException(429, "Too many failed attempts. Please wait a few minutes and try again.")
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(data.password, user.password_hash):
        _fail(key)
        raise HTTPException(401, "Email or password is not correct.")
    if not user.is_active:
        raise HTTPException(403, "This account has been deactivated. Please contact the administrator.")
    _failures.pop(key, None)
    return {"token": create_access_token(user.id), "user": user_out(user)}


@router.get("/me")
async def me(user: User = Depends(current_user)):
    return user_out(user)


@router.post("/forgot")
async def forgot(data: ForgotIn, db: Session = Depends(get_db)):
    """Always answers the same, so nobody can find out which emails have accounts."""
    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if user is not None and user.is_active:
        await issue_link(db, user, "reset")
    return {"ok": True, "message": "If an account exists for that email, a reset link has been sent."}


@router.post("/set-password")
async def set_password(data: SetPasswordIn, db: Session = Depends(get_db)):
    tok = db.scalar(select(EmailToken).where(EmailToken.token_hash == hash_token(data.token)))
    now = datetime.now(timezone.utc)
    exp = tok.expires_at if tok else None
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if tok is None or tok.used_at is not None or exp < now:
        raise HTTPException(400, "This link has expired or was already used. Ask for a new one.")
    user = db.get(User, tok.user_id)
    if user is None or not user.is_active:
        raise HTTPException(400, "This account is not active.")
    user.password_hash = hash_password(data.password)
    tok.used_at = now
    db.commit()
    return {"ok": True, "email": user.email}


@router.post("/change-password")
async def change_password(data: ChangePasswordIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(data.current_password, user.password_hash):
        raise HTTPException(400, "Your current password is not correct.")
    user.password_hash = hash_password(data.new_password)
    db.commit()
    return {"ok": True}
