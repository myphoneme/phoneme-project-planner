"""Builds the five planning documents and keeps their version history.

The app writes the structure, tables and IDs itself. The AI only fills small,
bounded pieces (one requirement, one set of test scenarios, one short paragraph),
which keeps a small local model reliable.
"""
import json
import re
from collections import OrderedDict
from datetime import datetime

from sqlalchemy.orm import Session

from ..models import DEPLOY_KIND, DOC_KINDS, Document, DocumentVersion, Feature, Project
from ..prompts import system as P
from . import llm
from .jobs import JobCtx
from .planner import details_of, feature_list
from .standards import DEFAULT_STACK, FOLDER_TREE, company_rules
from .text import bullets, clip, lim, parse_labeled, parse_pipe_lines, slug, tidy_list

# What becomes out of date when something changes.
AFFECTED = {
    "idea": list(DOC_KINDS),
    "understanding": list(DOC_KINDS),
    "features": ["PROJECT", "PRD", "TECHNICAL", "TESTING", "AI"],
    "stack": ["TECHNICAL", "AI", DEPLOY_KIND],  # the script backs up and migrates the chosen database
}


# ------------------------------------------------------------------ storage

def get_doc(db: Session, pid: int, kind: str) -> Document | None:
    return next((d for d in db.query(Document).filter(Document.project_id == pid, Document.kind == kind)), None)


def save_document(db: Session, pid: int, kind: str, content: str, reason: str) -> Document:
    """Stores a new version. reason: generated | edited | restored."""
    doc = get_doc(db, pid, kind)
    if doc is None:
        doc = Document(project_id=pid, kind=kind, current_version=0)
        db.add(doc)
        db.flush()
    doc.current_version += 1
    doc.content = content
    doc.outdated = False
    if reason == "generated":
        doc.hand_edited = False
    elif reason == "edited":
        doc.hand_edited = True
    db.add(DocumentVersion(document_id=doc.id, version=doc.current_version, content=content, reason=reason))
    db.commit()
    return doc


def mark_outdated(db: Session, pid: int, change: str) -> None:
    for kind in AFFECTED.get(change, []):
        doc = get_doc(db, pid, kind)
        if doc is not None:
            doc.outdated = True
    db.commit()


# ------------------------------------------------------------------ helpers

def _today() -> str:
    return datetime.now().strftime("%d %b %Y")


def _by_module(features: list[Feature]) -> "OrderedDict[str, list[Feature]]":
    out: OrderedDict[str, list[Feature]] = OrderedDict()
    for f in features:
        out.setdefault(f.module or "General", []).append(f)
    return out


def _tag(f: Feature) -> str:
    return "User" if f.source == "user" else "AI"


def _section(text: str, heading: str) -> str:
    m = re.search(rf"(?ims)^##\s*{re.escape(heading)}[^\n]*\n(.*?)(?=^##\s|\Z)", text or "")
    return m.group(1).strip() if m else ""


def _context(p: Project, n: int = 1500) -> str:
    return clip(p.summary or p.idea, lim(n))


def _feature_lines(features: list[Feature]) -> str:
    return "\n".join(f"- {f.code} {f.module}: {f.name}" for f in features)


# ------------------------------------------------------------------ PROJECT.md

async def gen_project(db: Session, p: Project, ctx: JobCtx, features: list[Feature]) -> str:
    ctx.progress("Writing PROJECT.md: problem and outcome")
    problem = await llm.ask(
        P.BASE,
        f"{_context(p)}\n\nWrite the problem this product solves and the outcome it should deliver, "
        "as two short paragraphs, at most 90 words in total. No headings.",
        max_tokens=220, temperature=0.2,
    )
    ctx.progress("Writing PROJECT.md: users")
    users = await llm.ask(
        P.BASE,
        f"{_context(p)}\n\nList who will use this product. At most 5 bullets, each with one line on what they need. "
        "Use only people named or clearly implied in the text above.",
        max_tokens=220, temperature=0.2,
    )
    ctx.progress("Writing PROJECT.md: exclusions")
    excl = await llm.ask(
        P.BASE,
        f"{_context(p)}\n\nList anything explicitly OUT of scope or postponed according to the text above, as bullets. "
        "If the text does not say, reply exactly: None stated.",
        max_tokens=160, temperature=0.1,
    )
    open_points = _section(p.summary, "Open points") or "None recorded."

    mods = _by_module(features)
    rows = ["| Module | Features | Source |", "|---|---|---|"]
    for mod, fs in mods.items():
        u = sum(1 for f in fs if f.source == "user")
        a = len(fs) - u
        src = ", ".join(x for x in (f"{u} user" if u else "", f"{a} AI suggestion" if a else "") if x)
        rows.append(f"| {mod} | {', '.join(f.name for f in fs)} | {src} |")
    n_user = sum(1 for f in features if f.source == "user")
    research = ""
    for part in re.split(r"(?m)^## ", p.research or ""):
        head, _, body = part.strip().partition("\n")
        if head and body.strip() and not head.startswith(">"):
            research += f"- **{head}:** {clip(' '.join(body.split()), 260)}\n"

    return f"""# {p.title} — Project Overview

> Generated by Phoneme Project Planner on {_today()}. Source tags: **[User]** came from the user's own idea or words; **[AI]** was suggested by the AI during research or discussion and confirmed by the user.

## 1. Problem and desired outcome
{problem.strip()}

## 2. Users
{tidy_list(users)}

## 3. Scope: modules
{chr(10).join(rows)}

Full requirements are in `PRD.md` (IDs R01 onward).

## 4. Exclusions and deferrals
{tidy_list(excl)}

## 5. Research summary
{research.strip() or 'No research notes recorded.'}

## 6. Where the ideas came from
- {n_user} of {len(features)} features came from the user.
- {len(features) - n_user} were suggested by the AI and kept by the user.
- Each requirement in `PRD.md` carries its own source tag.

## 7. Open decisions
{open_points}

## 8. Documents
| Document | Purpose |
|---|---|
| `PROJECT.md` | This overview, which also serves as the business requirements |
| `PRD.md` | Requirements by module with stable IDs |
| `TECHNICAL.md` | Stack, architecture, folder structure and implementation order |
| `TESTING.md` | Test scenarios for every requirement ID |
| `AI.md` | Instructions for AI coding tools working on this project |
"""


# ------------------------------------------------------------------ PRD.md

async def ensure_details(db: Session, p: Project, ctx: JobCtx, features: list[Feature], *, force: bool, label: str) -> None:
    total = len(features)
    for i, f in enumerate(features, start=1):
        if f.details and not force:
            continue
        ctx.progress(f"{label} ({i}/{total}): {f.name}")
        text = await llm.ask(
            P.REQUIREMENT,
            f"Product: {p.title}\nContext: {_context(p, 700)}\nModule: {f.module}\nFeature: {f.name}\nDescription: {f.description}",
            max_tokens=200, temperature=0.2,
        )
        got = parse_labeled(text, ["Actor", "Trigger", "Expected result", "Business rules"])
        f.details = json.dumps({
            "actor": got.get("Actor") or "Not specified",
            "trigger": got.get("Trigger") or "Not specified",
            "result": got.get("Expected result") or (f.description or "Not specified"),
            "rules": got.get("Business rules") or "None stated",
        })
        db.commit()


async def gen_prd(db: Session, p: Project, ctx: JobCtx, features: list[Feature]) -> str:
    await ensure_details(db, p, ctx, features, force=True, label="Writing PRD.md")
    out = [
        f"# {p.title} — Product Requirements",
        "",
        f"> Generated on {_today()}. Requirement IDs are stable: they do not change when other features are removed. "
        "Source: **[User]** = from the user, **[AI]** = suggested by the AI and kept by the user.",
        "",
    ]
    for mod, fs in _by_module(features).items():
        out += [f"## Module: {mod}", ""]
        for f in fs:
            d = details_of(f)
            out += [
                f"### {f.code} — {f.name}  `[{_tag(f)}]`",
                f"- **What:** {f.description or f.name}",
                f"- **Actor:** {d.get('actor', 'Not specified')}",
                f"- **Trigger:** {d.get('trigger', 'Not specified')}",
                f"- **Expected result:** {d.get('result', 'Not specified')}",
                f"- **Business rules:** {d.get('rules', 'None stated')}",
                f"- **Source:** {f.source_ref or ('User idea' if f.source == 'user' else 'AI suggestion')}",
                "",
            ]
    return "\n".join(out)


# ------------------------------------------------------------------ TECHNICAL.md

async def gen_technical(db: Session, p: Project, ctx: JobCtx, features: list[Feature]) -> str:
    mods = _by_module(features)
    ctx.progress("Writing TECHNICAL.md: architecture")
    arch = await llm.ask(
        P.BASE,
        f"Product: {p.title}\n{_context(p, 900)}\n\nModules:\n" + "\n".join(f"- {m}" for m in mods) +
        "\n\nStack: FastAPI backend, React with Vite frontend, SQLite database, nginx and systemd.\n"
        "Describe in at most 110 words how these modules fit together in this stack. No code.",
        max_tokens=240, temperature=0.2,
    )
    ctx.progress("Writing TECHNICAL.md: data")
    data = await llm.ask(
        P.BASE,
        f"Product: {p.title}\nFeatures:\n{clip(_feature_lines(features), lim(1500))}\n\n"
        "List the main database tables this product needs, as bullets: table name and its key columns. "
        "At most 10 bullets. Use only what the features need.",
        max_tokens=330, temperature=0.2,
    )

    pg = p.db_choice == "postgres"
    stack_rows = ["| Area | Choice | Basis |", "|---|---|---|"]
    for area, choice in DEFAULT_STACK:
        basis = "Phoneme default"
        if area == "Database":
            if pg:
                choice = "PostgreSQL through SQLAlchemy and Alembic"
                basis = "Phoneme default for large projects. AI proposed it, the user confirmed."
            else:
                choice = "SQLite through SQLAlchemy and Alembic (WAL mode)"
                basis = "Phoneme default. " + ("The user confirmed it." if p.db_choice == "sqlite" else "")
        stack_rows.append(f"| {area} | {choice} | {basis.strip()} |")

    api_rows = ["| Module | Route prefix | Requirements |", "|---|---|---|"]
    for mod, fs in mods.items():
        api_rows.append(f"| {mod} | `/api/{slug(mod)}` | {', '.join(f.code for f in fs)} |")

    order = ["1. **Foundation:** repository layout, configuration through `.env`, database and Alembic migrations, `/health` endpoint, `deploy.sh`."]
    for i, (mod, fs) in enumerate(mods.items(), start=2):
        order.append(f"{i}. **{mod}:** {', '.join(f.code for f in fs)}.")
    order.append(f"{len(mods) + 2}. **Test and deploy:** run the scenarios in `TESTING.md`, then deploy with `deploy.sh`.")

    overrides = p.stack_notes.strip() or "None. The Phoneme default stack applies."
    db_note = f"\n\n**Database decision:** {p.db_reason}" if p.db_reason else ""
    return f"""# {p.title} — Technical Design

> Generated on {_today()}. The stack and layout below are the Phoneme defaults unless an override is listed in section 2.

## 1. Stack
{chr(10).join(stack_rows)}{db_note}

## 2. Overrides and technical decisions
{overrides}

## 3. Architecture
{arch.strip()}

## 4. Folder structure
```
{FOLDER_TREE.format(name=slug(p.title))}
```
Start the backend from `backend/` with `uvicorn app.main:app`.

## 5. Data
{tidy_list(data)}

## 6. API outline
{chr(10).join(api_rows)}

All routes live under `/api`. Add one router per module in `backend/app/api/`.

## 7. Conventions (defaults, no company rules supplied yet)
- Python follows PEP 8 with `snake_case`. React components use `PascalCase`.
- Secrets and settings come from environment variables in `.env`. Never commit `.env` or the database file.
- Every database change is an Alembic migration.
- Temporary files go in `.tmp/`, which is git-ignored.
- Keep the requirement ID (for example `R03`) in commit messages and test names.

## 8. Implementation order
{chr(10).join(order)}

## 9. Deployment
Run on the company server with systemd and nginx, without Docker. `deploy.sh` pulls the latest code, installs dependencies,
runs migrations, restarts the service, rebuilds the frontend and checks the result. The database file lives outside the cloned folder and is backed up before each deploy.
"""


# ------------------------------------------------------------------ TESTING.md

async def gen_testing(db: Session, p: Project, ctx: JobCtx, features: list[Feature]) -> str:
    await ensure_details(db, p, ctx, features, force=False, label="Preparing requirements for TESTING.md")
    total = len(features)
    for i, f in enumerate(features, start=1):
        ctx.progress(f"Writing TESTING.md ({i}/{total}): {f.name}")
        d = details_of(f)
        text = await llm.ask(
            P.SCENARIOS,
            f"Feature: {f.name}\nDescription: {f.description}\nActor: {d.get('actor')}\nTrigger: {d.get('trigger')}\n"
            f"Expected result: {d.get('result')}\nBusiness rules: {d.get('rules')}",
            max_tokens=260, temperature=0.2,
        )
        rows = [r for r in parse_pipe_lines(text) if len(r) >= 3][:4]
        labels = ["Normal case", "Alternative case", "Failure or boundary case", "Extra case"]
        scen = []
        for n, r in enumerate(rows):
            name = r[0] if len(r[0]) > 3 and not re.fullmatch(r"(scenario\s*)?\d+[.):]?", r[0].strip(), re.I) else labels[min(n, 3)]
            scen.append({"name": name, "input": r[1], "expect": " ".join(r[2:])})
        if not scen:
            scen = [{"name": "Main flow", "input": f"{d.get('actor', 'User')}: {d.get('trigger', f.name)}", "expect": d.get("result", f.description)}]
        f.scenarios = json.dumps(scen)
        db.commit()

    out = [
        f"# {p.title} — Test Plan",
        "",
        f"> Generated on {_today()}. Every requirement ID in `PRD.md` has at least one scenario. Add scenarios by hand where you know of more cases.",
        "",
        "## Coverage",
        "| Requirement | Feature | Scenarios |",
        "|---|---|---|",
    ]
    for f in features:
        n = len(json.loads(f.scenarios)) if f.scenarios else 0
        out.append(f"| {f.code} | {f.name} | {n} |")
    out.append("")
    for mod, fs in _by_module(features).items():
        out += [f"## Module: {mod}", ""]
        for f in fs:
            out += [f"### {f.code} — {f.name}", "", "| # | Scenario | Input and action | Expected result |", "|---|---|---|---|"]
            for i, s in enumerate(json.loads(f.scenarios or "[]"), start=1):
                cell = lambda t: str(t).replace("|", "/").replace("\n", " ")  # noqa: E731
                out.append(f"| {f.code}-T{i} | {cell(s['name'])} | {cell(s['input'])} | {cell(s['expect'])} |")
            out.append("")
    return "\n".join(out)


# ------------------------------------------------------------------ AI.md

def gen_ai(p: Project, features: list[Feature]) -> str:
    pg = p.db_choice == "postgres"
    problem = " ".join(re.sub(r"^\s*[\u2022*\-]+\s*", "", l).strip() for l in (_section(p.summary, "Problem") or "").splitlines() if l.strip()) or clip(p.idea, 500)
    mods = _by_module(features)
    stack = "\n".join(f"- **{a}:** {('PostgreSQL through SQLAlchemy and Alembic' if pg else c) if a == 'Database' else c}" for a, c in DEFAULT_STACK)
    rules = company_rules()
    company = rules if rules else "No company rules have been supplied yet. Follow the defaults in `TECHNICAL.md`."
    overrides = f"\n\nOverrides chosen for this project:\n{p.stack_notes.strip()}" if p.stack_notes.strip() else ""
    return f"""# AI.md — Instructions for AI coding tools

These instructions apply to any AI coding tool (Claude Code, Codex, Gemini and others) working on **{p.title}**.

## Project
{clip(problem, 600)}

Modules: {', '.join(mods) or 'none yet'}.

## Read first
1. `docs/PROJECT.md` for the goal, users, scope and open decisions.
2. `docs/PRD.md` for the requirements. Read only the module you are working on.
3. `docs/TECHNICAL.md` for the stack, folder structure and implementation order.
4. `docs/TESTING.md` for the scenarios your work must pass.

## Stack and structure
{stack}{overrides}

Use the folder structure in `TECHNICAL.md` section 4. Start the backend from `backend/` with `uvicorn app.main:app`.

## Rules for you
- Build only what `PRD.md` lists. If something is not in `PRD.md`, stop and ask the user before adding it.
- Work one requirement at a time, in the order in `TECHNICAL.md` section 8.
- Keep requirement IDs (for example `R03`) in commit messages, test names and code comments where they help.
- If a requirement is unclear or two documents disagree, ask the user. Do not guess.
- Never commit secrets, `.env`, the database file or anything in `.tmp/`.
- Put temporary files in `.tmp/`.
- Change the database only through Alembic migrations.
- Do not add dependencies the stack does not need. Say why when you add one.

## Testing
- Every requirement has scenarios in `TESTING.md`. Write or run tests for them before calling a requirement done.
- Report any scenario you could not run, and why.

## Progress
Progress tracking is to be defined by the team. Until then, tell the user which requirement IDs are done at the end of each session.

## Company rules
{company}
"""


# ------------------------------------------------------------------ job

async def generate_documents(db: Session, pid: int, ctx: JobCtx, kinds: list[str]) -> None:
    p = db.get(Project, pid)
    features = feature_list(db, pid)
    for kind in DOC_KINDS:  # fixed dependency order
        if kind not in kinds:
            continue
        p = db.get(Project, pid)
        features = feature_list(db, pid)
        if kind == "PROJECT":
            content = await gen_project(db, p, ctx, features)
        elif kind == "PRD":
            content = await gen_prd(db, p, ctx, features)
        elif kind == "TECHNICAL":
            content = await gen_technical(db, p, ctx, features)
        elif kind == "TESTING":
            content = await gen_testing(db, p, ctx, features)
        else:
            content = gen_ai(p, features)
        save_document(db, pid, kind, content, "generated")
    p = db.get(Project, pid)
    if p.stage == "documents" or p.stage == "features":
        p.stage = "documents"
    db.commit()


def all_docs_exist(db: Session, pid: int) -> bool:
    have = {d.kind for d in db.query(Document).filter(Document.project_id == pid)}
    return all(k in have for k in DOC_KINDS)


__all__ = ["DEPLOY_KIND", "AFFECTED", "generate_documents", "save_document", "mark_outdated", "get_doc", "all_docs_exist", "bullets"]
