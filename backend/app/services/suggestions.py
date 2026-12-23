"""Suggested replies for the chat box (kept in memory only: a suggestion is cheap to make again).

One state per project. Real work always has priority: starting any job or sending a message cancels a
suggestion that is still being written, so the one-at-a-time AI gateway is free at once.
"""
import asyncio

# project_id -> {"message_id": int, "status": "working"|"ready"|"failed", "text": str, "task": asyncio.Task | None}
_state: dict[int, dict] = {}


def get(pid: int) -> dict | None:
    return _state.get(pid)


def view(pid: int) -> dict:
    s = _state.get(pid)
    if not s:
        return {"status": "none", "text": "", "message_id": None, "proposal": False}
    return {"status": s["status"], "text": s["text"], "message_id": s["message_id"], "proposal": s.get("proposal", False)}


def cancel(pid: int) -> None:
    s = _state.pop(pid, None)
    if s and s.get("task") and not s["task"].done():
        s["task"].cancel()


def put(pid: int, message_id: int, task: asyncio.Task | None) -> dict:
    s = {"message_id": message_id, "status": "working", "text": "", "proposal": False, "task": task}
    _state[pid] = s
    return s
