"""Test setup: a throw-away database and a fake AI, so tests are fast and never touch the real gateway."""
import os
import re
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="planner-test-")
os.environ["DATABASE_PATH"] = str(Path(_tmp) / "test.db")
os.environ["PHONEME_API_KEY"] = "test-key"
os.environ["ADMIN_EMAIL"] = "admin@example.com"
os.environ["SECRET_KEY"] = "test-secret-key-test-secret-key-1234"
os.environ["SMTP_HOST"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

OUTBOX = Path(_tmp) / "outbox.log"


async def fake_chat(messages, **_kwargs):
    system = messages[0]["content"]
    user = messages[-1]["content"]
    if "Answer the QUESTION using ONLY the TEXT" in system:
        return "We have a receptionist who books the appointments."
    if "Propose ONE sensible answer" in system:
        return "Sure: We would reschedule by moving the booking to the next free slot."
    if "modules (functional areas)" in system:
        return "Appointments\nReminders\nCore features"
    if "List the features of ONE module" in system:
        if "MODULE: Appointments" in user:
            return "Book appointment | The receptionist books an appointment.\nReschedule appointment | The receptionist moves an appointment.\nPayment Gateway | Take online payments.\nFeature name | One-sentence description"
        return "SMS reminder | A patient gets an SMS reminder one day before.\nSocial media sharing | Share on social media."
    if "clearly NEW" in system:
        return "NONE"
    if "Reply with exactly these four lines" in system:
        return "Actor: Receptionist\nTrigger: Opens the calendar\nExpected result: The change is saved\nBusiness rules: None stated"
    if "exactly 3 test scenarios" in system:
        return "Normal case | Book a free slot | Appointment saved\nSecond case | Move to another day | Appointment moved\nFailure case | Book a taken slot | Error is shown"
    if "shared understanding" in system:
        return "## Problem\n- Booking is manual.\n\n## Users\n- Receptionist\n\n## Goal\n- Faster booking.\n\n## Scope (modules and key features)\n- Appointments, Reminders\n\n## Decisions made\n- No online payments in the first version.\n\n## Open points\nNone"
    if "ask the 3 most important questions" in user:
        return "1. Who uses it?\n2. What must they do?\n3. What is in version one?"
    if "chat with your colleague" in system:
        return "Understood. Suggestion: add an SMS reminder. Who are the users?"
    if "Update the discussion notes" in system:
        return "- notes"
    if "bullet list" in system:  # research
        return "- A finding about the idea (https://example.com)"
    return "Generated text."


@pytest.fixture(scope="session")
def client():
    from app.services import llm

    llm.chat = fake_chat
    from app.main import app

    with TestClient(app) as c:
        yield c


def token_from_outbox(to: str) -> str:
    text = OUTBOX.read_text(encoding="utf-8")
    blocks = [b for b in text.split("=== ") if f"To: {to}" in b]
    return re.findall(r"token=([\w-]+)", blocks[-1])[-1]
