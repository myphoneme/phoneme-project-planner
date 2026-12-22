# Phoneme Project Planner — Product Requirements

> Written on 22 Dec 2026 from the working application. Requirement IDs are stable. Source: **[User]** = asked for by the product owner, **[AI]** = suggested by Claude and kept. "Where" names the screen or code that implements it.

## Module: Accounts

### R01 — Administrator creates accounts `[User]`
- **What:** The administrator enters an email and optional name. The account starts with no password.
- **Actor:** Administrator
- **Trigger:** "Create and email link" on the Admin page
- **Expected result:** The person receives an email with a one-time link to choose a password. The link expires after 24 hours.
- **Where:** `api/admin.py`, `pages/Admin.jsx`

### R02 — People choose and reset their own password by email `[User]`
- **What:** A set-password page opened from the emailed link. "Forgot your password?" sends a reset link (valid 1 hour).
- **Actor:** Any user
- **Trigger:** Opening the link, or submitting the forgot form
- **Expected result:** The password is saved; each link works once. The forgot form gives the same answer for every email so nobody can find out which emails have accounts.
- **Where:** `api/auth.py`, `pages/Public.jsx`

### R03 — Sign in and out `[User]`
- **What:** Email and password sign-in; the session lasts 12 hours.
- **Business rules:** More than 8 failed attempts in 10 minutes are refused for a while `[AI]`. Deactivated accounts cannot sign in and existing sessions stop working.

### R04 — Change own password `[User]`
- **What:** A dialog in the sidebar asks for the current and the new password (at least 8 characters).

### R05 — Deactivate and reactivate accounts `[User]`
- **What:** The administrator can deactivate an account without deleting its projects, and activate it again. "Resend link" repeats the setup email.

### R06 — Database backup download `[AI]`
- **What:** The administrator downloads a consistent copy of the whole SQLite database. Backups are manual for now, as the owner decided `[User]`.

## Module: Projects and history

### R07 — Create a project with a name `[User]`
- **What:** "+ New project" asks for a required project name and a "Research competitors" switch.
- **Business rules:** The switch is off by default `[User]`. The name is never replaced by one made from the idea.

### R08 — Project history in the sidebar `[User]`
- **What:** All of a person's projects are listed with their current step, newest first, like Claude's chat history. Opening one resumes where it was left. The title can be renamed; a project can be deleted after a confirmation.

### R09 — Share a copy `[User]`
- **What:** The owner enters another user's email. That person receives an independent copy of everything: idea, research, chat, features, documents with versions, deploy settings.
- **Business rules:** The copy is labelled "Copied from …". Changes never travel in either direction. Only an active account can receive a copy. Blocked while the AI is working.

### R10 — Only the owner sees a project `[AI]`
- **What:** Other people, including the administrator, get "not found" for a project that is not theirs.

## Module: Planning flow

### R11 — Describe the idea `[User]`
- **What:** A free text box. Research needs at least a sentence.

### R12 — AI research `[User]`
- **What:** Feasibility, challenges and risks, ways to implement it, suggested modules, optional enhancements. "Similar products and competitors" is added only when the competitor switch is on. The switch can be changed on the Idea step.
- **Expected result:** Sections appear one by one while the AI works. The first chat message lists what was researched and says when competitors were skipped.

### R13 — Discussion with follow-up questions `[User]`
- **What:** A chat where the AI restates what it understood, may make one suggestion, and asks at most two questions. Older messages are condensed into notes so long chats fit the model's context.

### R14 — Shared understanding `[User]`
- **What:** The AI writes Problem, Users, Goal, Scope, Decisions made and Open points. The user edits the text freely and confirms. The screen tells the user to read every line, because the small model can add or drop things.

### R15 — Frame features `[User]`
- **What:** The AI proposes modules, then features per module (at most 4 per module, 20 in total) and up to 3 enhancements. Features not grounded in the discussion or research are dropped, and anything the user excluded (for example "no online payments") is removed.
- **Business rules:** Each feature has a stable code (R01, R02, …) that never changes when others are removed. Each is tagged User or AI.

### R16 — Edit, add and remove features before documents `[User]`
- **What:** Every field is editable and saved when the cursor leaves it. New features can be added by hand.

### R17 — Database proposal `[User]`
- **What:** SQLite by default; PostgreSQL is proposed only when the user's own words signal large scale (thousands of users, many concurrent users, millions of rows). The user confirms or changes the choice before documents are written.

## Module: Documents

### R18 — Write the five documents `[User]`
- **What:** `PROJECT.md`, `PRD.md`, `TECHNICAL.md`, `TESTING.md`, `AI.md`, in that order. Each requirement in the PRD carries its source tag. Every PRD requirement has at least one test scenario in `TESTING.md`.
- **Business rules:** The stack and folder layout are the Phoneme defaults unless the user states an override.

### R19 — Hand editing and version history `[User]`
- **What:** Documents can be edited by hand and every save is a new version. Any earlier version can be viewed and restored (restoring creates a new version).
- **Business rules:** Regenerating a hand-edited document asks first. The earlier versions remain.

### R20 — Out-of-date marking and selective regeneration `[User]`
- **What:** Changing features marks PROJECT, PRD, TECHNICAL, TESTING and AI out of date. Changing the stack or database marks TECHNICAL and AI. Changing the idea marks all five. One button regenerates only the out-of-date ones.

### R21 — Download everything `[AI]`
- **What:** One zip with the documents (and the deploy script when it exists).

## Module: Deployment

### R22 — Deploy script `[User]`
- **What:** After the five documents exist, the planner asks for the details it cannot guess (project folder, repository, branch, service name, health URL, database file, and so on) and writes `deploy.sh`.
- **Expected result:** The script checks the server, backs up the database, pulls the code, updates the backend and runs migrations, restarts the service, builds the frontend, reloads nginx, checks health, prints a coloured summary, and prints rollback instructions (rollback is never automatic).

## Cross-cutting requirements

### R23 — The AI runs one job at a time `[AI]`
- Long work runs in the background; the page shows the current step and can be left and reopened. A project allows one job at a time. A job interrupted by a server restart is shown as failed, never as running forever.

### R24 — Company AI gateway only `[User]`
- The app talks only to the Phoneme AI gateway. The API key is held in `backend/.env` and never reaches the browser.

### R25 — Plain, professional interface `[User]`
- Dark sidebar with project history, a six-step progress bar, cards, and clear messages that never blame the user.
