"""The planning conversation: research, discussion, shared understanding and feature framing."""
import json
import logging
import re

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Document, Feature, Message, Project
from ..prompts import system as P
from . import llm
from .jobs import JobCtx
from .text import bullets, clip, est_tokens, keywords, lim, parse_pipe_lines

log = logging.getLogger("planner.plan")


def _project(db: Session, pid: int) -> Project:
    p = db.get(Project, pid)
    if p is None:
        raise llm.LLMError("This project no longer exists.")
    return p


def user_text(p: Project) -> str:
    """Everything the user themself wrote: used to tell user ideas from AI suggestions."""
    return "\n".join([p.idea] + [m.content for m in p.messages if m.role == "user" and not m.ai_suggested])


def research_digest(p: Project, per_section: int) -> str:
    parts = re.split(r"(?m)^## ", p.research or "")
    out = []
    for part in parts:
        part = part.strip()
        if part:
            head, _, body = part.partition("\n")
            out.append(f"{head}: {clip(' '.join(body.split()), per_section)}")
    return "\n".join(out)


# ------------------------------------------------------------------ research

async def run_research(db: Session, pid: int, ctx: JobCtx) -> None:
    p = _project(db, pid)
    idea = clip(p.idea, lim(1200))
    sections: list[str] = []
    web_ok = True
    note = ""
    tasks = [t for t in P.RESEARCH_TASKS if p.research_competitors or t[0] != P.COMPETITOR_HEADING]
    total = len(tasks)
    for i, (heading, task, wants_web) in enumerate(tasks, start=1):
        ctx.progress(f"Researching ({i}/{total}): {heading}")
        prior = ""
        if not wants_web and sections:
            prior = "\n\nWhat the research found so far:\n" + clip("\n".join(sections), lim(1500))
        user = f"Product idea:\n{idea}{prior}\n\nTask: {task}"
        text = ""
        use_web = wants_web and web_ok
        try:
            text = await llm.ask(P.RESEARCH, user, max_tokens=320, temperature=0.3, web_search=use_web)
        except llm.WebSearchUnavailable:
            web_ok = False
            note = "Web search was not available, so these notes come from the model's own knowledge and may be out of date."
            text = await llm.ask(P.RESEARCH, user, max_tokens=320, temperature=0.3)
        text = text.strip() or "No answer was produced for this part."
        sections.append(f"## {heading}\n{text}")
        # save as we go so the user can already read finished parts
        p = _project(db, pid)
        p.research = "\n\n".join(sections)
        db.commit()

    if note:
        p = _project(db, pid)
        p.research = f"> {note}\n\n" + p.research
        db.commit()

    ctx.progress("Preparing my first questions")
    p = _project(db, pid)
    questions = await llm.ask(
        P.BASE,
        f"Product idea:\n{idea}\n\nResearch notes:\n{research_digest(p, lim(260))}\n\n{P.FIRST_QUESTIONS}",
        max_tokens=260,
        temperature=0.4,
    )
    intro = (
        "I have researched your idea. Open the **Research** tab to read what I found "
        + ("(similar products, feasibility, challenges, ways to implement it, suggested modules and optional enhancements).\n\n"
           if p.research_competitors else
           "(feasibility, challenges, ways to implement it, suggested modules and optional enhancements). "
           "I did not look at competitors, because you switched that off.\n\n")
        + "To understand the product fully, I need to ask:\n\n" + questions
    )
    p = _project(db, pid)
    db.add(Message(project_id=pid, role="assistant", author_name="Planner AI", content=intro))
    if p.stage in ("idea", "discuss"):
        p.stage = "discuss"
    db.commit()


# ------------------------------------------------------------------ discussion

def _system_for_chat(p: Project) -> str:
    parts = [P.DISCUSS, "", "PRODUCT IDEA:", clip(p.idea, lim(900))]
    digest = research_digest(p, lim(200))
    if digest:
        parts += ["", "RESEARCH NOTES (short):", clip(digest, lim(1100))]
    if p.memory:
        parts += ["", "EARLIER DISCUSSION NOTES:", clip(p.memory, lim(1000))]
    return "\n".join(parts)


def _history(p: Project, system: str, max_out: int) -> list[dict]:
    """Newest messages that still fit the context window (older ones live in Project.memory)."""
    budget = llm.prompt_budget(max_out) - est_tokens(system) - 10
    msgs = [m for m in p.messages if m.in_context]
    chosen: list[dict] = []
    used = 0
    for m in reversed(msgs):
        cost = est_tokens(m.content) + 6
        if chosen and used + cost > budget:
            break
        chosen.append({"role": m.role, "content": clip(m.content, lim(1800))})
        used += cost
    chosen.reverse()
    while chosen and chosen[0]["role"] != "user":  # the model expects the chat to open with the user
        chosen.pop(0)
    return chosen


async def reply(db: Session, pid: int, ctx: JobCtx) -> None:
    ctx.progress("Thinking about your message")
    p = _project(db, pid)
    system = _system_for_chat(p)
    history = _history(p, system, 420)
    answer = await llm.chat(
        [{"role": "system", "content": system}] + history, max_tokens=420, temperature=0.5
    )
    db.add(Message(project_id=pid, role="assistant", author_name="Planner AI", content=answer or "I could not form an answer. Please rephrase."))
    db.commit()
    await compact_memory(db, pid, ctx)


_LEAD = re.compile(r"^(here(?:'s| is)[^:\n]*:|sure[,!.:]?|reply:|colleague:|me:)\s*", re.I)


_FACTUAL = re.compile(
    r"\b(who|whom|whose|how many|how large|how big|how much|which (?:team|teams|department|people|users|roles?)|"
    r"your (?:company|team|users|organi[sz]ation|current|existing)|currently|at the moment|already (?:use|have)|existing|"
    r"budget|deadline|timeline|pain points?|use cases?|requirements?|responsible|target audience)\b", re.I)


def split_questions(text: str) -> list[str]:
    """The questions the AI asked, in order (numbered or bulleted lines, or sentences ending with a question mark)."""
    qs = []
    for line in (text or "").splitlines():
        line = re.sub(r"^\s*(?:\d+[.)]|[-*\u2022])\s*", "", line.replace("**", "")).strip()
        qs += [x.strip() for x in re.findall(r"[^.?!]*\?", line) if len(x.strip()) > 8]
    seen, out = set(), []
    for q in qs:
        if q.lower() not in seen:
            seen.add(q.lower())
            out.append(q)
    return out[:3]


def is_factual(question: str) -> bool:
    """About the colleague's own situation (answered only from what they said) or an open design choice (the AI may propose)."""
    return bool(_FACTUAL.search(question))


def _one_sentence(text: str) -> str:
    t = _LEAD.sub("", " ".join((text or "").split())).strip().strip('"\u201c\u201d')
    parts = [x.strip() for x in re.split(r"(?<=[.!?])\s+", t) if x.strip()]
    kept = [x for x in parts if x[-1] in ".!?"][:2]
    return " ".join(kept)[:260]


async def build_suggestion(questions: list[str], idea: str, said: list[str]) -> tuple[str, bool]:
    """(draft, contains_a_proposal). Facts only from the user's words; design questions get a labelled proposal."""
    material = keywords(idea + "\n" + "\n".join(said))
    text_block = clip(idea + "\n" + "\n".join(said), lim(1100))
    lines: list[str] = []
    proposal = False
    for q in questions:
        if is_factual(q):
            raw = await llm.ask(P.SUGGEST_FACT, f"TEXT:\n{text_block}\n\nQUESTION:\n{q}", max_tokens=60, temperature=0)
            ans = _one_sentence(raw)
            kw, qk = keywords(ans), keywords(q)
            grounded = bool(kw) and len(kw & material) / len(kw) >= 0.6 and len(kw & qk) / len(kw) < 0.7
            if grounded and not re.match(r"none\b", ans, re.I):
                lines.append(ans)
        else:
            raw = await llm.ask(P.SUGGEST_PROPOSE, f"PRODUCT IDEA:\n{clip(idea, lim(700))}\n\nQUESTION:\n{q}", max_tokens=80, temperature=0.2)
            ans = _one_sentence(raw)
            if ans and not re.match(r"none\b", ans, re.I):
                lines.append(ans)
                proposal = True
    if len(lines) > 1:
        lines = [f"{i}. {x}" for i, x in enumerate(lines, 1)]
    return "\n".join(lines)[:900], proposal


async def suggest_reply(pid: int, message_id: int) -> tuple[str, bool]:
    """A draft answer to the consultant's last message. Returns ('', False) when there is nothing honest to offer."""
    from ..db import SessionLocal

    with SessionLocal() as db:
        p = _project(db, pid)
        last = next((m for m in reversed(p.messages) if m.role == "assistant"), None)
        if not last or last.id != message_id:
            return "", False
        said = [m.content for m in p.messages if m.role == "user" and m.id < last.id and not m.ai_suggested]
        idea, questions = p.idea, split_questions(last.content)
    if not questions:
        return "", False
    return await build_suggestion(questions, idea, said)


async def compact_memory(db: Session, pid: int, ctx: JobCtx) -> None:
    """Fold older messages into Project.memory so long discussions never overflow the context window."""
    p = _project(db, pid)
    live = [m for m in p.messages if m.in_context]
    threshold = int(llm.prompt_budget(420) * 0.55)
    if sum(est_tokens(m.content) for m in live) <= threshold or len(live) < 6:
        return
    ctx.progress("Saving notes from the discussion")
    old = live[: len(live) // 2]
    transcript = "\n".join(f"{'Colleague' if m.role == 'user' else 'Consultant'}: {clip(m.content, lim(700))}" for m in old)
    notes = await llm.ask(
        P.MEMORY,
        f"Existing notes:\n{clip(p.memory, lim(1000)) or '(none)'}\n\nNew discussion to add:\n{clip(transcript, lim(2200))}",
        max_tokens=330,
        temperature=0.2,
    )
    if notes.strip():
        p.memory = notes.strip()
        for m in old:
            m.in_context = False
        db.commit()


# ------------------------------------------------------------------ shared understanding

async def write_understanding(db: Session, pid: int, ctx: JobCtx) -> None:
    ctx.progress("Writing our shared understanding")
    p = _project(db, pid)
    chat_lines = [
        f"{'Colleague' if m.role == 'user' else 'Consultant'}: {clip(m.content, lim(600))}"
        for m in p.messages
        if m.in_context
    ]
    recent = clip("\n".join(chat_lines[-10:]), lim(2000))
    prompt = (
        f"IDEA:\n{clip(p.idea, lim(900))}\n\nEARLIER DISCUSSION NOTES:\n{clip(p.memory, lim(900)) or '(none)'}\n\n"
        f"RECENT DISCUSSION:\n{recent}\n\nWrite the shared understanding now."
    )
    text = await llm.ask(P.ALIGN, prompt, max_tokens=520, temperature=0.1)
    p = _project(db, pid)
    p.summary = text.strip()
    p.stage = "align"
    db.commit()


# ------------------------------------------------------------------ features

def next_code(p: Project, existing: list[Feature]) -> str:
    """The next requirement code. A code is never given out twice in a project, even after its feature is deleted,
    because older document versions still refer to it."""
    nums = [int(f.code[1:]) for f in existing if re.fullmatch(r"R\d+", f.code or "")]
    n = max(p.code_counter or 0, max(nums, default=0)) + 1
    p.code_counter = n
    return f"R{n:02d}"


def tag_source(name: str, description: str, user_words: set[str]) -> tuple[str, str]:
    """User idea if the user's own words cover the feature, otherwise an AI suggestion."""
    words = keywords(name) or keywords(description)
    if words and len(words & user_words) / len(words) >= 0.75:  # mostly the user's own words; otherwise treat as an AI suggestion
        return "user", "User idea or discussion"
    return "ai", "AI suggestion from research or discussion"


def _similar(a: str, b: str) -> bool:
    ka, kb = keywords(a), keywords(b)
    if not ka or not kb:
        return a.strip().lower() == b.strip().lower()
    return len(ka & kb) / len(ka | kb) >= 0.6


_PLACEHOLDER = {"feature name", "feature", "name", "module", "module name", "description", "one-sentence description",
                "one sentence description", "what it does", "tbd", "n/a"}


def _rows_to_features(rows: list[list[str]]) -> list[tuple[str, str, str]]:
    out = []
    for cells in rows:
        if len(cells) >= 3:
            module, name, desc = cells[0], cells[1], " ".join(cells[2:])
        else:
            module, name, desc = "General", cells[0], cells[1]
        name = name.strip(" .:-")
        if not name or len(name) > 120 or name.lower() in _PLACEHOLDER or desc.strip(" .:-").lower() in _PLACEHOLDER:
            continue  # the small model sometimes echoes the format instructions back as a row
        out.append((module.strip(" .:-")[:100] or "General", name[:120], desc.strip()[:400]))
    return out


_GENERIC_MODULE = re.compile(r"\b(core|required|excluded|delayed|optional|features?|key|main|other|misc\w*|general)\b", re.I)
_NEG = re.compile(
    r"\b(?:no|not|without|exclude|excluding|excluded|skip|never|don'?t want|do not want|out of scope)\s+(?:the\s+|any\s+|an?\s+)?"
    r"([a-z0-9][a-z0-9 \-/]{2,40}?)(?=\s+(?:in|for|at|on|from|by|during|until|yet|now|this|the first)\b|[.,;:!?\n)]|$)",
    re.I,
)
MAX_FEATURES = 20
PER_MODULE = 4


_SAME = {"alert": "notification", "reminder": "notification", "notify": "notification", "notif": "notification"}


def _canon(words: set[str]) -> set[str]:
    """Alerts, reminders and notifications mean the same thing when the user says 'no notifications'."""
    return {_SAME.get(w, w) for w in words}


def excluded_sets(text: str) -> list[set[str]]:
    """Things the user said they do NOT want, as keyword sets (for example 'no online payments')."""
    return [k for k in (_canon(keywords(m.group(1))) for m in _NEG.finditer(text or "")) if k]


def is_excluded(name: str, desc: str, excluded: list[set[str]]) -> bool:
    kw = _canon(keywords(f"{name} {desc}"))
    return any(ex and len(ex & kw) / len(ex) >= 0.5 for ex in excluded)


def clean_modules(text: str) -> list[str]:
    names: list[str] = []
    for line in bullets(text, 14):
        n = re.split(r"[:\u2013\u2014]| - ", line)[0].strip(" .\"'*`")
        if not (3 <= len(n) <= 40) or len(n.split()) > 4 or _GENERIC_MODULE.search(n):
            continue
        if n.lower() not in {x.lower() for x in names}:
            names.append(n[:1].upper() + n[1:])
    return names[:7]


async def frame_features(db: Session, pid: int, ctx: JobCtx) -> None:
    p = _project(db, pid)
    summary = clip(p.summary or p.idea, lim(1800))
    excluded = excluded_sets(user_text(p))
    chat_all = "\n".join(m.content for m in p.messages)
    material = keywords(f"{p.summary}\n{p.idea}\n{chat_all}\n{p.research}")

    ctx.progress("Framing the features: modules")
    mod_text = await llm.ask(P.MODULES, f"AGREED UNDERSTANDING:\n{summary}", max_tokens=120, temperature=0.1)
    modules = clean_modules(mod_text)
    if not modules:
        modules = ["Main"]

    found: list[tuple[str, str, str]] = []
    for i, mod in enumerate(modules, start=1):
        ctx.progress(f"Framing the features ({i}/{len(modules)}): {mod}")
        text = await llm.ask(
            P.MODULE_FEATURES,
            f"AGREED UNDERSTANDING:\n{summary}\n\nMODULE: {mod}\n\nList the features of this module now.",
            max_tokens=260, temperature=0.1,
        )
        n_mod = 0
        for _, name, desc in _rows_to_features(parse_pipe_lines(text)):
            kw = keywords(name)
            if n_mod >= PER_MODULE or len(found) >= MAX_FEATURES:
                break
            if not kw or len(kw & material) / len(kw) < 0.5:  # not grounded in the discussion or research
                continue
            if is_excluded(name, desc, excluded) or any(_similar(name, n) for _, n, _ in found):
                continue
            found.append((mod, name, desc))
            n_mod += 1
    if not found:
        raise llm.LLMError("I could not turn the discussion into a feature list. Please try again, or add features by hand.")

    # optional enhancements from the research, kept as AI suggestions
    p = _project(db, pid)
    enh = ""
    for part in re.split(r"(?m)^## ", p.research or ""):
        if part.startswith("Optional enhancements"):
            enh = part.partition("\n")[2].strip()
    if enh and len(found) < MAX_FEATURES:
        ctx.progress("Checking optional enhancements")
        have = "\n".join(f"- {n}" for _, n, _ in found)
        extra_text = await llm.ask(
            P.FRAME_EXTRA,
            f"FEATURE LIST:\n{have}\n\nOPTIONAL ENHANCEMENTS:\n{clip(enh, lim(900))}",
            max_tokens=300, temperature=0.2,
        )
        enh_kw = keywords(enh)
        modules_lc = {m.lower(): m for m in modules}
        added = 0
        for module, name, desc in _rows_to_features(parse_pipe_lines(extra_text)):
            kw = keywords(name)
            if not kw or added >= 3:
                continue
            already = any(_similar(name, n) or len(kw & keywords(f"{n} {d}")) / len(kw) >= 0.6 for _, n, d in found)
            grounded = len(kw & enh_kw) / len(kw) >= 0.4  # must come from the research, not be invented
            if already or not grounded or is_excluded(name, desc, excluded):
                continue
            found.append((modules_lc.get(module.lower(), "Enhancements"), name, desc))
            added += 1

    # replace the old list
    p = _project(db, pid)
    for f in list(p.features):
        db.delete(f)
    db.flush()
    if not db.scalar(select(func.count()).select_from(Document).where(Document.project_id == pid)):
        p.code_counter = 0  # no documents refer to the old codes yet, so a fresh list may start again at R01
    user_words = keywords(user_text(p))
    created: list[Feature] = []
    for module, name, desc in found:
        src, ref = tag_source(name, desc, user_words)
        f = Feature(
            project_id=pid, module=module, name=name, description=desc, source=src, source_ref=ref,
            position=len(created), code=next_code(p, created),
        )
        created.append(f)
        db.add(f)
    p.stage = "features"
    db.commit()


# ------------------------------------------------------------------ database proposal

_BIG_WORDS = re.compile(
    r"\b(millions?|lakhs?|crores?|thousands of (?:users|customers|records|transactions)|high[- ]traffic|"
    r"enterprise[- ]scale|multi[- ]tenant|real[- ]time analytics|multiple servers|nationwide|across the country)\b", re.I)
_COUNT = re.compile(r"\b(\d[\d,]*)\s*\+?\s*(concurrent|simultaneous|active)?\s*(users|customers|clients|patients|employees|students|members|requests)\b", re.I)


def scale_signal(text: str) -> str:
    """Returns a short phrase when the user's own words point to a large system, else ''.

    Rule-based on purpose: the 3B model labelled a small clinic app as LARGE every time (checked on 22 Dec 2026).
    """
    m = _BIG_WORDS.search(text)
    if m:
        return f'you mentioned "{m.group(0)}"'
    for num, qualifier, noun in _COUNT.findall(text):
        n = int(num.replace(",", "") or 0)
        if n >= 1000 or (qualifier and n >= 50):
            return f'you mentioned {num} {qualifier + " " if qualifier else ""}{noun}'.replace("  ", " ")
    return ""


async def propose_database(db: Session, pid: int, ctx: JobCtx) -> None:
    ctx.progress("Checking which database fits")
    p = _project(db, pid)
    signal = scale_signal(user_text(p) + "\n" + (p.summary or ""))
    if signal:
        proposal = "postgres"
        reason = f"This looks like a larger system ({signal}). PostgreSQL handles many simultaneous users and large data better than SQLite."
    else:
        proposal = "sqlite"
        reason = "Nothing in your description points to many simultaneous users or very large data, so SQLite is enough and keeps deployment simple. You can still switch to PostgreSQL."
    p.db_proposal = proposal
    p.db_reason = reason
    if proposal == "sqlite" and not p.db_choice:
        p.db_choice = "sqlite"  # the default; nothing to ask
    p.stage = "documents"
    db.commit()


def feature_dict(f: Feature) -> dict:
    return {
        "id": f.id, "code": f.code, "module": f.module, "name": f.name, "description": f.description,
        "source": f.source, "source_ref": f.source_ref, "position": f.position,
    }


def details_of(f: Feature) -> dict:
    try:
        return json.loads(f.details) if f.details else {}
    except ValueError:
        return {}


def feature_list(db: Session, pid: int) -> list[Feature]:
    return list(db.scalars(select(Feature).where(Feature.project_id == pid).order_by(Feature.position, Feature.id)))
