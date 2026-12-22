# Phoneme Project Planner

An internal web app that turns a rough product idea into a project plan: research, a chat to agree on the idea, a shared understanding, features, and five documents (`PROJECT.md`, `PRD.md`, `TECHNICAL.md`, `TESTING.md`, `AI.md`), then a `deploy.sh` for the server. The AI is the Phoneme AI gateway (a local model). Documents: `docs/PROJECT.md`, `docs/PRD.md`, `docs/TECHNICAL.md`, `docs/TESTING.md` and `AI.md` (for AI coding tools). `docs/DECISIONS.md` lists what was agreed and what was assumed. `DISCUSSION.md` and `SKILL.md` at the root are the earlier ChatGPT-era files, kept for reference only.

**Stack:** FastAPI (Python 3.12) · React + Vite · SQLite (SQLAlchemy + Alembic) · systemd + nginx · no Docker.

## Run it on your computer

Backend (from `backend/`):

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env        # then fill in PHONEME_API_KEY, SECRET_KEY and ADMIN_EMAIL
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Frontend (from `frontend/`):

```powershell
npm install
npm run dev                    # http://localhost:5173, forwards /api to the backend
```

If the backend is not on port 8000, put `VITE_API_PROXY=http://localhost:PORT` in `frontend/.env.local`.

On first start the app creates the administrator from `ADMIN_EMAIL`. With no `SMTP_HOST` set, emails are not sent: the link is written to `backend/data/outbox.log`. Open the "set-password" link from there to choose the administrator password.

## Settings (`backend/.env`)

| Setting | Meaning |
|---|---|
| `SECRET_KEY` | Signs login tokens. Long random value. Required in production. |
| `DATABASE_PATH` | SQLite file. Keep it outside the cloned folder in production. |
| `PHONEME_API_BASE`, `PHONEME_API_KEY`, `LLM_MODEL` | The AI gateway. Never commit the key. |
| `LLM_CONTEXT_TOKENS`, `LLM_OUTPUT_TOKENS`, `LLM_OVERHEAD_TOKENS` | Gateway limits. Raise the first two when the DGX Spark model is installed. |
| `APP_URL` | Address users open. Used in emailed links. |
| `SMTP_*` | Mail server for account and reset emails. |
| `ADMIN_EMAIL`, `ADMIN_NAME` | First administrator, created only when the database has no users. |

Company-wide rules for every generated `AI.md` go in `backend/app/prompts/company_rules.md`.

## Tests

```powershell
cd backend
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
```

## Deploy

Server: systemd + nginx. Copy `deploy/phoneme-planner.service` and `deploy/nginx-phoneme-planner.conf`, edit the paths, then run `./deploy.sh` (edit the settings block at its top first). `deploy/backup-db.sh` copies the database; the admin page also has a "Download backup" button.
