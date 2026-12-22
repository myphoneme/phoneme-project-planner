"""Administrator: create and deactivate accounts. The administrator never sees or sets passwords and cannot open other people's projects."""
import sqlite3
import tempfile
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from ..config import get_settings
from ..db import get_db
from ..models import User
from .auth import issue_link
from .deps import admin_user

router = APIRouter(prefix="/api/admin", tags=["admin"])


class NewUser(BaseModel):
    email: EmailStr
    name: str = Field(default="", max_length=120)


def _out(u: User) -> dict:
    return {
        "id": u.id, "email": u.email, "name": u.name, "is_admin": u.is_admin, "is_active": u.is_active,
        "password_set": bool(u.password_hash), "created_at": u.created_at.isoformat() if u.created_at else None,
    }


@router.get("/users")
async def list_users(_: User = Depends(admin_user), db: Session = Depends(get_db)):
    return [_out(u) for u in db.scalars(select(User).order_by(User.created_at))]


@router.post("/users")
async def create_user(data: NewUser, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    email = data.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=email, name=data.name.strip() or email.split("@")[0])
    db.add(user)
    db.commit()
    sent = await issue_link(db, user, "setup")
    return {**_out(user), "email_sent": sent}


@router.post("/users/{user_id}/resend-setup")
async def resend_setup(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")
    if user.password_hash:
        raise HTTPException(400, "This person has already chosen a password. They can use 'Forgot password'.")
    return {"email_sent": await issue_link(db, user, "setup")}


@router.post("/users/{user_id}/deactivate")
async def deactivate(user_id: int, me: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")
    if user.id == me.id:
        raise HTTPException(400, "You cannot deactivate your own account.")
    user.is_active = False
    db.commit()
    return _out(user)


@router.post("/users/{user_id}/activate")
async def activate(user_id: int, _: User = Depends(admin_user), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "User not found.")
    user.is_active = True
    db.commit()
    return _out(user)


@router.get("/backup")
async def download_backup(_: User = Depends(admin_user)):
    """A consistent copy of the SQLite file (safe while the app is running)."""
    src = Path(get_settings().database_path)
    if not src.exists():
        raise HTTPException(404, "There is no database file yet.")
    tmp = Path(tempfile.mkdtemp()) / f"planner-backup-{datetime.now():%Y%m%d-%H%M%S}.db"
    source = sqlite3.connect(str(src))
    dest = sqlite3.connect(str(tmp))
    try:
        source.backup(dest)
    finally:
        dest.close()
        source.close()

    def _cleanup() -> None:
        tmp.unlink(missing_ok=True)
        tmp.parent.rmdir()

    return FileResponse(tmp, filename=tmp.name, media_type="application/octet-stream", background=BackgroundTask(_cleanup))
