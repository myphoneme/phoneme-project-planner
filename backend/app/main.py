"""Phoneme Project Planner API.  Start with:  uvicorn app.main:app"""
import logging
from contextlib import asynccontextmanager

from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import select

from .api import admin, auth, projects
from .config import BASE_DIR, get_settings
from .db import SessionLocal
from .models import User
from .services import emailer
from .services.jobs import reset_stuck_jobs

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("planner")


def run_migrations() -> None:
    cfg = Config(str(BASE_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BASE_DIR / "migrations"))
    command.upgrade(cfg, "head")


async def ensure_first_admin() -> None:
    s = get_settings()
    if not s.admin_email:
        return
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            return
        admin_user = User(email=s.admin_email.lower(), name=s.admin_name, is_admin=True)
        db.add(admin_user)
        db.commit()
        await auth.issue_link(db, admin_user, "setup")
        log.warning("Created the first administrator %s and sent a setup link.", admin_user.email)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if get_settings().secret_key.startswith("dev-insecure"):
        log.warning("SECRET_KEY is the insecure development default. Set a long random SECRET_KEY in .env before real use.")
    run_migrations()
    reset_stuck_jobs()
    await ensure_first_admin()
    yield


app = FastAPI(title=get_settings().app_name, lifespan=lifespan)
app.include_router(auth.router)
app.include_router(admin.router)
app.include_router(projects.router)


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/api/health")
async def api_health():
    return {"status": "ok"}


_ = emailer  # imported so the module logs at startup
