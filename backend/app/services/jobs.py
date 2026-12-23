"""Runs long AI work in the background while the browser polls the project for progress.

A request would otherwise outlive nginx's proxy timeout (the CPU model can take minutes).
"""
import asyncio
import logging
from collections.abc import Awaitable, Callable

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from ..db import SessionLocal
from ..models import Project
from . import suggestions
from .llm import LLMError

log = logging.getLogger("planner.jobs")
_tasks: set[asyncio.Task] = set()


class JobCtx:
    def __init__(self, project_id: int):
        self.project_id = project_id

    def progress(self, text: str) -> None:
        with SessionLocal() as s:
            s.execute(update(Project).where(Project.id == self.project_id).values(job_label=text[:200]))
            s.commit()


JobFn = Callable[..., Awaitable[None]]


def start_job(db: Session, project: Project, label: str, fn: JobFn, *args) -> None:
    if project.job_status == "running":
        raise HTTPException(409, "The AI is already working on this project. Please wait until it finishes.")
    suggestions.cancel(project.id)  # real work first
    project.job_status = "running"
    project.job_label = label
    project.job_error = ""
    db.commit()
    task = asyncio.get_running_loop().create_task(_run(project.id, fn, args))
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _run(project_id: int, fn: JobFn, args: tuple) -> None:
    status, error = "idle", ""
    try:
        with SessionLocal() as s:
            await fn(s, project_id, JobCtx(project_id), *args)
    except LLMError as e:
        status, error = "error", str(e)
    except Exception:  # noqa: BLE001
        log.exception("Job failed for project %s", project_id)
        status, error = "error", "Something went wrong while the AI was working. Please try again."
    with SessionLocal() as s:
        s.execute(
            update(Project).where(Project.id == project_id).values(job_status=status, job_label="", job_error=error)
        )
        s.commit()


def reset_stuck_jobs() -> None:
    """Called at startup: a job cannot survive a restart."""
    with SessionLocal() as s:
        s.execute(
            update(Project)
            .where(Project.job_status == "running")
            .values(job_status="error", job_label="", job_error="The server restarted while the AI was working. Please try again.")
        )
        s.commit()
