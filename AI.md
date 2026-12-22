# AI.md — Instructions for AI coding tools

These instructions apply to any AI coding tool (Claude Code, Codex, Gemini and others) working on **Phoneme Project Planner**.

## Project

An internal web app that turns a rough product idea into a plan: research with the company's local AI, a chat until both sides agree, a shared understanding, features, five documents (`PROJECT.md`, `PRD.md`, `TECHNICAL.md`, `TESTING.md`, `AI.md`) and a `deploy.sh`. Everyone is a "user"; one administrator creates and deactivates accounts.

## Read first

1. `docs/PROJECT.md` for the goal, users, scope and open points.
2. `docs/PRD.md` for the requirements (R01…R25). Read only the module you are changing.
3. `docs/TECHNICAL.md` for the stack, folder layout, data model, API and how the AI client works.
4. `docs/TESTING.md` for what is covered and what is not.
5. `docs/DECISIONS.md` for what the owner agreed and which assumptions are still unreviewed.

## Stack and structure

- **Backend:** FastAPI on Python 3.12, entry point `backend/app/main.py`, start with `uvicorn app.main:app` from `backend/`.
- **Database:** SQLite through SQLAlchemy 2 and Alembic (batch mode). Migrations run automatically at start.
- **Frontend:** React + Vite in `frontend/`. Plain CSS in `frontend/src/styles.css`. No UI framework.
- **Server:** systemd and nginx, no Docker. Files are in `deploy/`; `deploy.sh` at the root updates the server.
- **AI:** the Phoneme AI gateway through `backend/app/services/llm.py`. All prompts live in `backend/app/prompts/system.py`.
- **Temporary files** go in `.tmp/` (git-ignored). Do not put anything permanent there.

Layout: `backend/app/{api,models,services,prompts}`, `backend/migrations`, `backend/tests`, `frontend/src/{pages,components}`, `deploy/`, `docs/`.

## Commands

```powershell
# backend (from backend/)
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q                       # must stay green
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000

# frontend (from frontend/)
npm install
npm run dev
npm run build                                              # must compile before you finish
```

If port 8000 or 5173 is taken, run on another port and set `VITE_API_PROXY=http://localhost:PORT` in `frontend/.env.local`.

## Rules for working in this repository

**Safety and secrets**
- Never print, log, commit or copy the AI key, SMTP password or `SECRET_KEY`. They live only in `backend/.env`, which is git-ignored.
- `.tmp/` holds a PDF that contains a live AI key. Never zip, upload, commit or quote it.
- Never send project content, user emails or any private data to a service other than the Phoneme AI gateway and the configured SMTP server.
- **Git:** work directly on `main`, with no branches or pull requests. Commit after every working feature or bug fix, once `pytest` and `npm run build` pass. Check `git status` first so no secret (`backend/.env`, `.tmp/`, database files) is staged. Do not push unless the owner asks. To go back to the last working state, use `git log` and `git revert` or `git reset --hard <commit>` (only after confirming with the owner).

**The small AI model is the main constraint**
- The model is small (4,096 tokens, one request at a time). Keep each AI call small and single-purpose. Build structure (tables, IDs, templates) in code, not in the prompt.
- Always bound output and validate it: parse it, drop what is ungrounded, cap counts. Never trust a model answer to be well formed.
- Do not read model limits from constants in code; use the settings (`LLM_CONTEXT_TOKENS`, `LLM_OUTPUT_TOKENS`, `LLM_OVERHEAD_TOKENS`) and `lim()` in `services/text.py`.
- When you change a prompt, run the real pipeline once (see `docs/TESTING.md` section 4) and read the output. The fake AI in the tests cannot judge quality.

**Behaviour that must not break**
- Requirement and feature codes (R01…) never change or get reused.
- Sharing is copying. Nothing a recipient does may reach the original, and the reverse.
- Only a project's owner may read it. The administrator has no override.
- A hand-edited document is never overwritten without an explicit confirmation, and every change keeps its earlier version.
- One AI job per project at a time; long work runs in the background and the page polls.
- Run one uvicorn worker only (jobs and the AI semaphore live in the process).
- Forgot-password must give the same answer for every address.
- `deploy.sh` values must stay shell-quoted. Never build shell text by plain string joining.

**Code style**
- Keep API files thin; put logic in `services/`.
- Add an Alembic migration for every table or column change (batch mode for SQLite) and a test for new behaviour.
- Plain, polite user-facing messages that say what happened and what to do next. Never blame the user.
- Frontend: plain CSS with the design tokens at the top of `styles.css`; keep forms labelled and keyboard-usable.

## Testing

Every change must keep `pytest` green and `npm run build` compiling. Add tests for new behaviour in `backend/tests` (`test_flow.py` for end-to-end API paths, `test_helpers.py` for pure functions). List new manual checks in `docs/TESTING.md`.

## Keeping the documents current

Update the document that owns a fact when it changes: scope and users in `PROJECT.md`, behaviour in `PRD.md` (new IDs, never renumber), design in `TECHNICAL.md`, tests in `TESTING.md`, and unreviewed assumptions in `DECISIONS.md`.

## Progress

Progress tracking is to be defined by the team (`PROGRESS.md` is parked).

## Company rules

None supplied yet. Add them to `backend/app/prompts/company_rules.md`; they are also copied into every `AI.md` the planner generates.
