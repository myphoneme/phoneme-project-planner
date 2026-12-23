# Decisions, assumptions and open items

Written on 22 Dec 2026 while building the first version. Read this first when you come back.

## What was agreed (from the conversation)

- **Product:** an internal web app, not a portable skill. It replaces the earlier ChatGPT "planner skill" design (`.tmp/DISCUSSION.md`, `.tmp/SKILL.md`).
- **Flow:** Idea → Research → chat (follow-up questions) → both sides agree → shared understanding → frame features → five documents → `deploy.sh`.
- **Research:** the AI researches the idea: similar products, feasibility, challenges, ways to implement it, suggested modules, optional enhancements. The old "never suggest features" rule no longer applies.
- **Documents:** `PROJECT.md`, `PRD.md`, `TECHNICAL.md`, `TESTING.md`, `AI.md`. `PROGRESS.md` is parked for later discussion.
- **Source of ideas** is stored in the documents (`[User]` or `[AI]` on each requirement). The user can remove or change features before documents are written.
- **People:** everyone is just a "user". The administrator only creates and deactivates accounts. People choose and reset their own passwords by email.
- **History:** a sidebar list of projects, like Claude. Save and resume.
- **Sharing = copying.** The other person gets an independent copy of everything, labelled "Copied from …". Nothing flows back.
- **Documents can be edited by hand.** Every save and regeneration is a new version. Regenerating a hand-edited document asks first.
- **Dependencies:** feature changes affect PRD, TECHNICAL, TESTING, AI. Stack changes affect TECHNICAL and AI. Idea changes affect all five.
- **Stack and layout:** the same defaults for every generated project (FastAPI, React + Vite, SQLite, systemd + nginx, no Docker, `.tmp/`). The AI proposes Postgres for large projects and the user confirms.
- **`deploy.sh`** is the last step. The planner asks for the server details it cannot know.

## What I decided without you (please review)

1. **`PROJECT.md` is also marked out of date when features change.** You listed PRD, TECHNICAL, TESTING, AI. PROJECT.md contains the module table, so it would go stale too. Easy to remove in `services/docs.py` (`AFFECTED["features"]`).
2. **Source tags are decided by a rule, not by the AI.** A feature is "User" when most of its words appear in what the user wrote (idea and chat). Otherwise it is "AI". The user can change it in the feature table.
3. **The database proposal is rule-based.** The 3B model called a small clinic app "LARGE" every time, so the proposal now looks for scale signals in the user's own words (millions, 5,000 users, 50 concurrent users, lakh/crore, multi-tenant). Bring the AI back into this decision once the larger model is installed.
4. **Guardrails around the small model** (observed in testing, not theoretical): it produced 42 features, invented "delayed" features, and suggested payment gateways after the user said no payments. Framing now asks for modules first, then at most 4 features per module (20 overall), drops anything not grounded in the discussion or research, and removes features the user excluded ("no online payments"). The shared-understanding step tells users to read every line.
5. **The AI answers one request at a time** (the gateway allows one). Long jobs run in the background and the browser polls, so nginx timeouts do not matter.
6. **The gateway adds about 600 tokens of its own instructions** to every request (measured on 22 Dec 2026), which leaves roughly 2,900 of the 4,096. This is the `LLM_OVERHEAD_TOKENS` setting. The model also introduces itself as a Phoneme assistant unless told not to, so every prompt says so.
7. **Accounts:** first administrator comes from `ADMIN_EMAIL`. Login attempts are limited (8 failures per 10 minutes per address and email). Login tokens last 12 hours and live in the browser's local storage. Forgot-password always gives the same answer so nobody can discover which emails exist.
8. **Sharing** needs an existing, active account for the recipient. It is blocked while the AI is working on the project.
9. **Without an SMTP server,** emails are written to `backend/data/outbox.log` (development only). Production needs real SMTP settings.
10. **`AI.md` progress line:** it says progress tracking is "to be defined by the team", since `PROGRESS.md` is parked.
11. **Company rules** for `AI.md` live in `backend/app/prompts/company_rules.md`. It is empty because none were supplied.
12. **Ports:** port 8000 and 5173 are in use on this computer by other programs, so testing ran on 8001 and 5174. The code defaults are 8000 and 5173.
13. **Dev admin** is `admin@example.com` (not a real address). Replace `ADMIN_EMAIL` in `.env` before real use, on a fresh database.

## Open items

- **Email service:** which SMTP server will send account and reset emails?
- **Model:** the DGX Spark model is undecided. After it is installed: set `LLM_MODEL`, raise `LLM_CONTEXT_TOKENS`/`LLM_OUTPUT_TOKENS`, re-test the prompts in `app/prompts/system.py`, and consider bringing the AI back into the database proposal.
- **Quality:** the 3B model writes serviceable but generic text and makes mistakes. People must read and correct each step. This is why every stage has an edit-and-confirm step.
- **`PROGRESS.md`:** parked.
- **Real server:** edit the paths in `deploy/` and the settings block of `deploy.sh`, add TLS to nginx, set a real `SECRET_KEY`, schedule backups.
- **Security:** the AI API key was shared in a PDF stored in this project's `.tmp/` folder. It is git-ignored, but if this folder is ever copied, zipped or committed, ask the API administrator to replace the key. The key is also in `backend/.env` (git-ignored).

## Testing done

Automated (`cd backend && .venv\Scripts\python -m pytest`): 20 tests, a fake AI, a throw-away database, about 5 seconds.
- Accounts: setup link works once, wrong password rejected, forgot-password gives the same answer for unknown emails, deactivation blocks sign-in and live sessions, normal users cannot reach admin routes, the admin cannot read anyone's projects.
- Pipeline: research, chat, understanding, feature framing (payments excluded when the user said no, ungrounded ideas dropped, stable R-codes, source tags), documents, hand edits with versions, the "hand-edited, overwrite?" guard, restore, the dependency map (features change = all five stale; stack change = TECHNICAL and AI only), deploy script missing-field check, zip export.
- Sharing: the copy is independent both ways and carries the "Copied from" label.
- Helpers: scale detection for SQLite vs PostgreSQL, exclusion matching, pipe-table parsing, deploy script quoting and `bash -n`.

Real AI (llama3.2:3b), through the API and in the browser: the whole flow from first sign-in to `deploy.sh` completed in about 3.5 minutes of AI time for a 9-feature project.

Browser: set-password page (mismatch error, success), sign-in, empty-history welcome, new project, research, chat, understanding, feature cards (edit on blur, remove), database proposal, document writing with live progress, admin page (create account).

Not tested: real SMTP delivery (the dev outbox file is used), PostgreSQL, Linux/systemd/nginx deployment, many users at once.

## QA review by Codex (docs/review_from_chatGPT.md), and what was done with it

Reviewed on 22 Dec 2026, with the project owner away. Rule used: fix what is real and cheap, skip what would make the app bigger.

**Accepted and fixed** (one commit each)
- Placeholder rows such as "Feature name" no longer become features; uncertain origin now defaults to AI (User needs 75% of the words to be the user's own); alerts, reminders and notifications count as one exclusion; the prompts tell the model not to re-ask known facts or call an exclusion a pain point.
- Requirement codes are never reused in a project (`projects.code_counter`, migration 0003, copied on share).
- The deploy script goes out of date when the database or stack changes: Copy and Download are disabled with a warning, and the zip leaves it out. The SQLite path field is marked required when SQLite is chosen, and there is one error banner.
- Unsaved document edits are kept when switching files, with an "Unsaved" marker, a browser leave-warning and a confirm before Regenerate.
- At 390 px no page overflows; dialogs keep Tab inside; solid primary buttons use the darker orange (4.9:1 contrast).

**Declined for now** (adds size without matching the risk for an internal tool)
- Coverage review strip, bulk reject, evidence links per feature, blocking generation until coverage is checked.
- Mobile drawer and stage menu, history search, "Resume" welcome page, compact feature rows with Undo, diff before restore, admin account cards. These are polish; revisit if people ask.
- ZIP download error message and the "Recommended database" wording: small, queued with the next UI pass.
- Limiting the first questions to two is only a prompt instruction; the 3B model may still ask three. A hard cap is better done when the larger model arrives.

**Not re-verified in a browser:** the unsaved-draft behaviour (build and logic checked only), a real-model run of the new prompt wording.

## Production server (deployed 23 Dec 2026)

- URL https://projectplanner.phoneme.in (certbot certificate, auto-renewing). The server is shared with other Phoneme projects.
- Code in `/home/project/phoneme-project-planner` (cloned over SSH), backend on `127.0.0.1:8400` (8000 is taken by another project), systemd unit `phoneme-planner` running as the system user `planner`, nginx file `/etc/nginx/conf.d/projectplanner.conf`.
- SQLite at `/var/lib/phoneme-planner/planner.db`, backups by `deploy.sh` in `/var/backups/phoneme-planner`. `backend/.env` exists only on the server (mode 600).
- Update: `cd /home/project/phoneme-project-planner && ./deploy.sh` as root. If a migration ever creates a new database file, run `chown -R planner:planner /var/lib/phoneme-planner`.

## Suggested replies in the chat (23 Dec 2026)

- After each AI message the box can show a grey AI draft of the user's reply. Tab (or the "Use suggestion" chip) puts it in the box, Esc dismisses it, typing your own text discards it. It is generated in the background and cancelled the moment any real AI work starts.
- The AI's last message is split into its questions (at most 3), and each is answered on its own. Questions about the user's own situation (who, which team, use cases, requirements, numbers) are answered only from the idea and the user's earlier words; the sentence is dropped when it is not grounded in them, because the 3B model invents facts. Open design questions (for example how slugs handle special characters) get a proposed answer, and the hint says it is an AI guess and the user's decision.
- A draft sent without any edit is stored as `ai_suggested` and is not counted as the user's own words when features are tagged User or AI. Costs one short AI call per question, cancelled as soon as real work starts.
