"""Sends account emails. Without SMTP settings, the message is written to data/outbox.log instead."""
import asyncio
import logging
import smtplib
from email.utils import formataddr
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path

from ..config import get_settings

log = logging.getLogger("planner.email")


def _send_smtp(msg: EmailMessage) -> None:
    s = get_settings()
    mode = (s.smtp_security or ("ssl" if s.smtp_port == 465 else "starttls" if s.smtp_starttls else "none")).lower()
    factory = smtplib.SMTP_SSL if mode in ("ssl", "tls") else smtplib.SMTP
    with factory(s.smtp_host, s.smtp_port, timeout=30) as server:
        if mode == "starttls":
            server.starttls()
        if s.smtp_user:
            server.login(s.smtp_user, s.smtp_password)
        server.send_message(msg)


async def send_email(to: str, subject: str, body: str) -> bool:
    """Returns True if handed to the mail server (or written to the dev outbox)."""
    s = get_settings()
    if not s.smtp_host:
        outbox = Path(s.database_path).parent / "outbox.log"
        outbox.parent.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
        with outbox.open("a", encoding="utf-8") as f:
            f.write(f"=== {stamp} | To: {to} | {subject}\n{body}\n\n")
        log.warning("SMTP not configured; email to %s written to %s", to, outbox)
        return True

    msg = EmailMessage()
    msg["From"] = formataddr((s.smtp_from_name, s.smtp_from_email)) if s.smtp_from_email else s.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    try:
        await asyncio.to_thread(_send_smtp, msg)
        return True
    except Exception:  # noqa: BLE001 - never leak SMTP details to the caller
        log.exception("Could not send email to %s", to)
        return False


def setup_email(name: str, link: str) -> tuple[str, str]:
    app = get_settings().app_name
    return (
        f"Your {app} account",
        f"Hello {name or 'there'},\n\nAn account has been created for you on {app}.\n"
        f"Choose your password here (the link works once and expires in 24 hours):\n\n{link}\n\n"
        "If you did not expect this email, you can ignore it.\n",
    )


def reset_email(name: str, link: str) -> tuple[str, str]:
    app = get_settings().app_name
    return (
        f"Reset your {app} password",
        f"Hello {name or 'there'},\n\nWe received a request to reset your password.\n"
        f"Choose a new password here (the link works once and expires in 1 hour):\n\n{link}\n\n"
        "If you did not ask for this, you can ignore this email. Your password stays as it is.\n",
    )
