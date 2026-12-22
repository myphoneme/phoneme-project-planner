# Phoneme Project Planner — Project Overview

> Written on 22 Dec 2026 from the real code and the conversation with the product owner. `[User]` = asked for by the owner. `[AI]` = suggested by Claude and kept.

## 1. Problem and desired outcome

Phoneme Solutions builds many internal and customer products. Each one starts as a rough idea in someone's head. Turning that idea into a written plan (what to build, what to leave out, how, how to test it, how to deploy it) takes days and the result differs from person to person.

This tool makes that first step fast and repeatable. A person describes an idea, the company's local AI researches it and discusses it with them, and when both agree the tool writes five standard documents and a `deploy.sh` for the server. Any AI coding tool (Claude Code, Codex, Gemini and others) can then read those documents and start building.

## 2. Users

Everyone is simply a "user". There are no roles except one technical one:

- **User:** creates projects, chats with the AI, edits features and documents, shares copies.
- **Administrator:** a user who can also create and deactivate accounts and download a database backup. The administrator cannot read other people's projects or passwords.

Expected load: about one person using the AI at a time (the local AI answers one request at a time).

## 3. The flow

1. **Idea** — the user names the project and describes the idea in their own words. A switch decides whether competitors are researched (off by default, because most projects are internal tools) `[User]`.
2. **Research and chat** — the AI researches feasibility, challenges, ways to implement, suggested modules and optional enhancements (and competitors if the switch is on), then asks follow-up questions. The chat continues until both sides agree.
3. **Understanding** — the AI writes a short shared understanding. The user reads and corrects every line, then confirms.
4. **Features** — the AI frames modules and features. The user edits, adds or removes them. Each feature records whether it came from the user or the AI.
5. **Documents** — `PROJECT.md`, `PRD.md`, `TECHNICAL.md`, `TESTING.md`, `AI.md`, with version history and hand editing.
6. **Deploy script** — a `deploy.sh` built from the server details the user supplies.

## 4. Scope

In scope (first version):

- Email-and-password accounts created by the administrator.
- Project history in a sidebar, with save and resume.
- Sharing a project as an independent copy.
- The six-step flow above, using the Phoneme AI gateway.
- Document versions, hand editing, out-of-date markers and selective regeneration.
- Download of all documents as a zip.

Out of scope for now:

- `PROGRESS.md` (parked for a later discussion).
- Live collaboration. Sharing is copying, by design.
- Roles and permissions beyond "administrator".
- Docker. Deployment is systemd and nginx.
- Mobile app. It is a responsive web page.

## 5. Constraints that shape the design

- **The AI is small and slow.** Today it is `llama3.2:3b` on CPU: 4,096 tokens of context, 1,024 of output, one request at a time. A larger model on a DGX Spark is expected later through the same gateway. The app therefore builds structure itself (tables, IDs, templates) and uses the AI only for small, bounded pieces of text.
- **Privacy.** The AI key stays on the server. Nothing about a project is sent anywhere except the company's own AI gateway.
- **Default stack for every generated project:** FastAPI (Python 3.12), React with Vite, SQLite (PostgreSQL proposed for large projects and confirmed by the user), systemd and nginx, no Docker.

## 6. Open points

- Which SMTP provider will send account emails in production.
- Which model runs on the DGX Spark, and the new token limits.
- What `PROGRESS.md` should contain.
- Company-wide rules for `AI.md` (`backend/app/prompts/company_rules.md` is empty).
- TLS certificate and real server paths for deployment.

See `docs/DECISIONS.md` for the assumptions made while the owner was away.
