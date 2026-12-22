# Phoneme Project Planner — Test Plan

> Written on 22 Dec 2026. Every requirement ID in `PRD.md` appears in the coverage table. "Auto" = an automated test in `backend/tests`. "Browser" = checked by hand in the browser on 22 Dec 2026. "Not tested" is stated plainly.

## How to run

```powershell
cd backend
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
.\.venv\Scripts\python -m pytest -q
```

Result on 22 Dec 2026: **16 passed** in about 5 seconds. The tests use a fake AI and a throw-away database, so they never touch the real gateway or your data. The real AI was exercised separately (section 4).

## 1. Coverage

| Req | Feature | Auto | Browser | Notes |
|---|---|---|---|---|
| R01 | Administrator creates accounts | yes | yes | |
| R02 | Set and reset password by email | yes | yes | Real email to a Gmail address was delivered on 22 Dec 2026 |
| R03 | Sign in and out, throttling | partly | yes | Wrong password and deactivated account tested; the 8-failure throttle itself has no test |
| R04 | Change own password | no | no | **Not tested** |
| R05 | Deactivate and reactivate | yes | no | |
| R06 | Database backup download | no | no | **Not tested** |
| R07 | Create project with name, competitor switch | yes | yes | |
| R08 | History, rename, delete | partly | yes | Delete has no test |
| R09 | Share a copy | yes | yes | |
| R10 | Only the owner sees a project | yes | no | |
| R11 | Describe the idea | yes | yes | |
| R12 | AI research with and without competitors | yes | yes | |
| R13 | Discussion | yes | yes | Memory folding of long chats is **not tested** |
| R14 | Shared understanding | yes | yes | |
| R15 | Frame features with guards | yes | yes | |
| R16 | Edit, add, remove features | yes | yes | |
| R17 | Database proposal | yes | yes | PostgreSQL branch tested only through `scale_signal` |
| R18 | Write the five documents | yes | yes | |
| R19 | Hand edit, versions, restore | yes | yes | |
| R20 | Out-of-date and selective regeneration | yes | no | |
| R21 | Zip download | yes | no | |
| R22 | Deploy script | yes | yes | Script passes `bash -n`; **never run on a real server** |
| R23 | One job at a time, stuck-job reset | partly | yes | Reset after a server restart is not tested |
| R24 | Company gateway only, key hidden | no | no | Checked by reading the code and `.env` handling |
| R25 | Interface | no | yes | Visual check only |

## 2. Automated tests (what each one proves)

`tests/test_flow.py`
- **test_01_accounts_and_privacy:** the first administrator's setup link works once and only once; a wrong password gets 401; the administrator creates two accounts that cannot sign in until they set a password; normal users get 403 on admin routes; the administrator gets 404 for someone else's project and sees none in their list; forgot-password gives the same answer for an unknown address; a reset link changes the password; a deactivated account cannot sign in and its existing token stops working; the reactivate call succeeds (sign-in after reactivation is not asserted).
- **test_02_planning_flow_documents_versions_sharing:** the full path: project created with a name and the competitor switch off; chat refused before research; research without competitors; chat; understanding; features framed (online payment feature absent because the user excluded it, an ungrounded feature absent, "Core features" module absent, codes unique and in order, source tags right); a feature renamed, one added by hand; database proposal SQLite; deploy refused before documents; five documents written; PRD has IDs and both source tags; every requirement has three scenarios; TECHNICAL names SQLite and `uvicorn app.main:app`; a hand edit makes version 2 and blocks silent regeneration with 409; overwrite makes version 3; restore makes version 4; deleting a feature marks all five out of date; regenerating only the stale ones clears the flags; a stack change marks only TECHNICAL and AI; the deploy script is refused with the list of missing fields and then written; the zip downloads; sharing: self-share 400, unknown user 404, success; the recipient has a labelled, complete, independent copy; the recipient's edits never reach the original; the original stays private.
- **test_03_competitor_research_switch:** the switch can be set at creation and changed later; with it on, research includes "Similar products and competitors" and the chat intro does not say competitors were skipped.

`tests/test_helpers.py`
- Parsing of AI pipe tables and labelled lines; exclusion matching ("no online payments" blocks Payment Gateway, not Weekly Report); scale detection for SQLite versus PostgreSQL (small clinic and 20 users stay SQLite; 5,000 users, 50 concurrent users, millions and "10 lakh" go to PostgreSQL); module-name cleaning; plural stemming; the deploy script asks for every field it cannot guess, rejects control characters, quotes hostile paths safely, and passes `bash -n`.

## 3. Manual browser checks (22 Dec 2026)

| # | Scenario | Result |
|---|---|---|
| B1 | Open the emailed set-password link; type two different passwords | Error "The two passwords are not the same." |
| B2 | Same page with matching passwords | "Your password is saved." then sign-in works |
| B3 | Empty history | Welcome screen and "No projects yet" message |
| B4 | New project: Create is disabled until a name is typed; switch is off | Pass |
| B5 | Research with the switch off, real AI | Five sections, no competitors, intro says so |
| B6 | Chat reply, "same page", confirm understanding | Pass |
| B7 | Features: rename on blur, remove one | Saved; IDs unchanged |
| B8 | Documents: live progress while writing; open PRD; edit and save | Version 2 shown with "Edited by hand" |
| B9 | Regenerate a hand-edited document | Warning names the file; declined, edit kept |
| B10 | Deploy tab after documents exist | Opens (was locked before a fix); empty Generate lists missing fields; with values the script appears |
| B11 | Share a copy to a second account, sign in as them | Copy labelled "from Administrator"; no Admin link |
| B12 | Admin page: create an account | Appears as "Waiting for password" with Resend and Deactivate |
| B13 | Real SMTP: resend setup link to a Gmail address | `email_sent: true`; delivery seen by the owner |

## 4. Real AI runs

- Full pipeline through the API against `llama3.2:3b`, nine features, about 3.5 minutes of AI time. The first uncontrolled run produced 42 features, invented delays and a payment feature the user had excluded; the guards described in `TECHNICAL.md` fixed that.
- Browser run on the same model for a sales follow-up tool: research, chat, understanding, 13 features, documents and deploy script all completed.
- Quality remains modest: text is generic and occasionally off. This is a model limit, which is why every stage is editable.

## 5. Not tested yet (do before real use)

1. Deployment on the Linux server: systemd service, nginx, TLS, `deploy.sh` end to end, rollback instructions.
2. PostgreSQL. The code is written for SQLite and Alembic; a PostgreSQL run has not been done.
3. Several people at once. The AI answers one request at a time; waiting users see "AI working…" but queue behaviour under load was not measured.
4. The login throttle, change-password, backup download, project delete, memory folding of a very long chat, and restart recovery have no automated test.
5. Accessibility with a screen reader, and phones (the layout collapses to one column but was not tried on a device).
6. The larger DGX Spark model: re-run section 4 after the switch.

## 6. Adding a scenario

Add a test to `backend/tests/test_flow.py` (end to end through the HTTP API with the fake AI) or `test_helpers.py` (pure functions). Use `login()` and `wait_idle()` from `test_flow.py`. Keep each test independent of the real gateway.
