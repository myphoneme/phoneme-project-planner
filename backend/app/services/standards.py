"""Phoneme default stack and layout. Every generated project starts from these unless the user overrides."""
from pathlib import Path

from ..config import BASE_DIR

DEFAULT_STACK = [
    ("Backend", "FastAPI on Python 3.12"),
    ("Frontend", "React with Vite"),
    ("Database", "SQLite through SQLAlchemy and Alembic (switch to Postgres for large projects)"),
    ("Web server", "nginx serves the built frontend and forwards /api to the backend"),
    ("Process manager", "systemd service for the backend. No Docker"),
    ("Source control and deploy", "GitHub. `deploy.sh` pulls the latest code, installs, migrates, rebuilds and restarts"),
]

FOLDER_TREE = """{name}/
├── backend/
│   ├── app/
│   │   ├── main.py          # start with: uvicorn app.main:app
│   │   ├── api/             # one router per module
│   │   ├── models/          # database tables
│   │   ├── services/        # business logic
│   │   └── prompts/         # AI prompts (if the product uses AI)
│   ├── migrations/          # Alembic
│   └── requirements.txt
├── frontend/                # React + Vite
├── deploy/                  # systemd unit, nginx config, backup script
├── docs/                    # PROJECT.md, PRD.md, TECHNICAL.md, TESTING.md
├── .tmp/                    # temporary development files (never committed)
├── .gitignore
├── AI.md                    # instructions for AI coding tools
├── deploy.sh
└── README.md"""

COMPANY_RULES_FILE = BASE_DIR / "app" / "prompts" / "company_rules.md"


def company_rules() -> str:
    """Rules added to every AI.md. Empty until management supplies them (edit company_rules.md)."""
    try:
        text = Path(COMPANY_RULES_FILE).read_text(encoding="utf-8")
    except OSError:
        return ""
    lines = [l for l in text.splitlines() if l.strip() and not l.strip().startswith("<!--") and not l.strip().startswith("#")]
    return "\n".join(lines).strip()
