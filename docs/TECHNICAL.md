# Phoneme Project Planner — Technical Design

> Written on 22 Dec 2026 from the working code. Paths are relative to the repository root.

## 1. Stack

| Area | Choice | Basis |
|---|---|---|
| Backend | FastAPI on Python 3.12 (developed on 3.14, code kept compatible) | Phoneme default |
| Database | SQLite (WAL mode) through SQLAlchemy 2 and Alembic | Phoneme default; about 1 AI user at a time, so no PostgreSQL needed |
| Frontend | React 19 + Vite 7, react-router 7, react-markdown, plain CSS | Phoneme default |
| Auth | bcrypt password hashes, signed JWT (HS256, 12 hours), one-time email tokens stored as SHA-256 hashes | Chosen |
| AI | Phoneme AI gateway, OpenAI-style API at `https://ai.phoneme.in/v1`, model `llama3.2:3b` | `.tmp/Phoneme-AI-API-Guide…pdf` |
| Email | SMTP (STARTTLS or SSL); development writes to `backend/data/outbox.log` | Chosen |
| Serving | nginx serves `frontend/dist` and forwards `/api` to uvicorn; systemd runs uvicorn; no Docker | Phoneme default |

## 2. Folder layout

```
backend/
  app/
    main.py              FastAPI app, startup (migrations, stuck-job reset, first admin), /health
    config.py            Settings from backend/.env (pydantic-settings)
    db.py                SQLite engine, session, pragmas
    security.py          password hashing, JWT, one-time tokens
    api/                 auth.py, admin.py, projects.py, deps.py   (HTTP only, thin)
    models/__init__.py   all tables
    services/            llm.py, planner.py, docs.py, jobs.py, deploy_script.py, emailer.py, standards.py, text.py
    prompts/             system.py (all AI prompts), company_rules.md
  migrations/            Alembic: 0001 initial tables, 0002 research_competitors
  tests/                 pytest (fake AI, throw-away database)
  requirements.txt, requirements-dev.txt, .env.example
frontend/
  src/                   main.jsx, App.jsx, api.js, auth.jsx, styles.css
    pages/               Public (login, forgot, set-password), Shell, Welcome, Admin, Project
    components/Common.jsx   Markdown, Modal, Spinner, Toggle, Logo
deploy/                  phoneme-planner.service, nginx-phoneme-planner.conf, backup-db.sh
deploy.sh                the project's own deploy script
docs/                    these documents
.tmp/                    temporary files (git-ignored; holds the AI guide PDF and test logs)
AI.md                    instructions for AI coding tools
```

## 3. Data model

| Table | Purpose |
|---|---|
| `users` | email, name, bcrypt hash, `is_admin`, `is_active` |
| `email_tokens` | hashed one-time tokens for setup and reset, with kind and expiry |
| `projects` | owner, title, stage, idea, research, rolling `memory`, `summary`, database proposal / reason / choice, `stack_notes`, `deploy_config` (JSON), `research_competitors`, copy label, background job status / label / error |
| `messages` | chat lines, role, author, `in_context` flag (false once folded into `memory`) |
| `features` | stable `code` (R01…), module, name, description, source (`user` / `ai`), position, `details` and `scenarios` (JSON, filled when documents are written) |
| `documents` | one row per kind (PROJECT, PRD, TECHNICAL, TESTING, AI, DEPLOY): content, current version, `hand_edited`, `outdated` |
| `document_versions` | every saved version with a reason (generated, edited, restored) |

Stages, in order: `idea → discuss → align → features → documents → deploy`. Stage only moves forward by actions; the user may go back to an earlier step.

## 4. HTTP API (all under `/api`, JSON, bearer token)

| Area | Routes |
|---|---|
| Auth | `POST /auth/login`, `GET /auth/me`, `POST /auth/forgot`, `POST /auth/set-password`, `POST /auth/change-password` |
| Admin | `GET/POST /admin/users`, `POST /admin/users/{id}/resend-setup`, `…/deactivate`, `…/activate`, `GET /admin/backup` |
| Projects | `GET/POST /projects`, `GET/PATCH/DELETE /projects/{id}`, `POST /projects/{id}/share` |
| Flow | `POST …/idea`, `…/research`, `…/messages`, `…/align/start`, `…/align/confirm`, `…/stage` |
| Features | `POST …/features/frame`, `POST/PATCH/DELETE …/features[/{fid}]`, `POST …/features/confirm` |
| Documents | `POST …/documents/generate`, `GET/PUT …/documents/{kind}`, `GET …/documents/{kind}/versions/{n}`, `POST …/documents/{kind}/restore`, `GET …/export` |
| Deploy | `GET /deploy/fields`, `PUT …/deploy-config`, `POST …/deploy/generate` |
| Misc | `GET /config`, `GET /health` and `/api/health` (no login) |

Rules enforced on the server: only the owner can read or change a project (others get 404); an action that needs the AI returns 409 while a job is running; a hand-edited document returns 409 with code `hand_edited` until `overwrite_edited` is sent; the deploy script returns 400 with code `missing` listing the fields still needed.

## 5. The AI client (`services/llm.py`)

- One global semaphore: only one request to the gateway at a time, as the gateway allows one generation with two queued.
- 429, 502, 503 and 504 are retried with a pause (up to 7 attempts). Timeout 180 seconds.
- Prompt budget = context size − measured gateway overhead (about 620 tokens, `LLM_OVERHEAD_TOKENS`) − output size − 40.
- `web_search` is requested for research parts; if the gateway refuses it, the call is repeated without it and the research notes say so.
- `lim()` in `services/text.py` scales text limits with `LLM_CONTEXT_TOKENS / 4096`, so a larger model automatically gets more context without code changes.

## 6. Background jobs (`services/jobs.py`)

Long work (research, replies, framing, documents, deploy script) runs with `asyncio.create_task`. Progress is stored in `projects.job_status / job_label / job_error`; the browser polls `GET /projects/{id}` every 2.5 seconds. One job per project. At startup any job still marked running is set to error. Because the web request returns immediately, nginx timeouts do not matter.

## 7. How documents are produced (`services/docs.py`, `services/planner.py`)

The app builds structure; the AI fills small pieces.

- **Research:** up to 6 calls (5 when the competitor switch is off); each is saved as soon as it finishes.
- **Chat:** system prompt = prompt + idea + short research digest + `memory`. When history grows, older messages are summarised into `memory` and flagged `in_context = false`.
- **Understanding:** one low-temperature call, headings fixed.
- **Features:** a modules call, then one call per module (max 4 each, 20 total), then up to 3 enhancements. Filters: grounded (at least half the keywords appear in the summary, idea, chat or research), de-duplicated, and not excluded by the user's negations. Source tag `user` or `ai` by keyword overlap with the user's own text.
- **Database proposal:** rule-based (`scale_signal`) because the 3B model always answered "large".
- **Documents:** PROJECT (problem, users, exclusions), PRD (tables, IDs and, per feature, four labelled lines), TECHNICAL (stack tables from `services/standards.py`, data and architecture text), TESTING (three scenarios per requirement, coverage table), AI (fixed template with company rules). Generated in that order.
- **Dependency map (`AFFECTED`):** idea changes mark all five out of date; feature changes mark all five; stack or database changes mark TECHNICAL and AI.
- **Versions:** `save_document` writes a version for every generation, edit and restore.

## 8. `deploy.sh` generation (`services/deploy_script.py`)

A fixed bash template with `@@PLACEHOLDERS@@`. Values are shell-quoted, so a path such as `/srv/it's mine; rm -rf /` stays data. Fields are validated (no newlines or control characters). Steps: checks, database backup, `git pull`, virtualenv and `pip`, Alembic, restart service, `npm ci` and build, nginx test and reload, health checks, coloured summary. Rollback is printed as instructions, not automatic.

## 9. Security notes

- The AI key lives only in `backend/.env` (git-ignored). The `.tmp/` folder holds a PDF that contains a live key and is git-ignored; do not copy or zip it.
- Setup and reset tokens are random, stored hashed, single use, and expire.
- Login attempts are throttled in memory (8 failures per 10 minutes); this resets when the server restarts.
- Forgot-password never reveals whether an address has an account.
- The JWT secret `SECRET_KEY` must be set to a long random value; the app logs a warning if the development default is still in use.
- Passwords are never written to logs. A failed email send logs the recipient address (not the link). In development the outbox file contains the links by design, so it must not exist on a real server (leave `SMTP_HOST` set).

## 10. Configuration (`backend/.env`)

`SECRET_KEY`, `DATABASE_PATH`, `PHONEME_API_BASE`, `PHONEME_API_KEY`, `LLM_MODEL`, `LLM_CONTEXT_TOKENS`, `LLM_OUTPUT_TOKENS`, `LLM_OVERHEAD_TOKENS`, `LLM_TIMEOUT`, `LLM_WEB_SEARCH`, `APP_URL`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_SECURITY` (`starttls`, `ssl` or `none`), `SMTP_FROM_EMAIL`, `SMTP_FROM_NAME`, `ADMIN_EMAIL`, `ADMIN_NAME`. Settings are read once at start; restart the backend after changing them.

## 11. Deployment

- Run: `uvicorn app.main:app` from `backend/`, under systemd (`deploy/phoneme-planner.service`).
- nginx (`deploy/nginx-phoneme-planner.conf`): serve `frontend/dist`, proxy `/api` to uvicorn, fall back to `index.html` for client-side routes. Add TLS before real use.
- Update: `./deploy.sh` (edit the settings block first). Migrations run on every start, and `deploy.sh` also runs them.
- Backup: `deploy/backup-db.sh`, or the administrator's "Download backup" button. Backups are manual.
- Keep the SQLite file outside the cloned folder so `git pull` never touches it.

## 12. Moving to the DGX Spark model

Change `LLM_MODEL`, raise `LLM_CONTEXT_TOKENS` and `LLM_OUTPUT_TOKENS`, restart. Then re-run the end-to-end test, re-read `prompts/system.py`, and consider using the AI again for the database proposal and the source tag.

## 13. Known limits

- The 3B model writes serviceable but generic text and sometimes invents or drops points; every step therefore has an edit-and-confirm screen.
- Login throttling is per process and in memory.
- One uvicorn worker is assumed (jobs and the AI semaphore live in the process). Do not run several workers.
- Real SMTP delivery, PostgreSQL, and a Linux deployment have not been exercised yet.
