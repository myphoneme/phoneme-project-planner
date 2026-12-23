"""Projects: history, planning stages, features, documents, deploy script and sharing."""
import asyncio
import io
import json
import re
import zipfile
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import (
    DEPLOY_KIND, DOC_KINDS, FILENAMES, STAGES, Document, DocumentVersion, Feature, Message, Project, User,
)
from ..services import docs as docsvc
from ..services import llm, planner, suggestions
from ..services.deploy_script import DEPLOY_FIELDS, invalid_fields, missing_fields, render_deploy_script
from ..services.jobs import start_job
from .deps import current_user, owned_project

router = APIRouter(prefix="/api", tags=["projects"])


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def title_from_idea(idea: str) -> str:
    """A short project title: the first sentence or clause, cut at a word boundary."""
    first = (idea.strip().splitlines() or [""])[0]
    first = re.split(r"(?<=[.!?:;])\s|,\s", first)[0].strip(" .,:;!?")
    if len(first) > 70:
        first = first[:70].rsplit(" ", 1)[0].strip(" .,:;!?-")
    return first or "Untitled project"


def stage_index(stage: str) -> int:
    return STAGES.index(stage) if stage in STAGES else 0


def detail(db: Session, p: Project) -> dict:
    db.refresh(p)  # always describe the saved state, never a list loaded before the change
    docs = list(db.scalars(select(Document).where(Document.project_id == p.id)))
    try:
        deploy = json.loads(p.deploy_config or "{}")
    except ValueError:
        deploy = {}
    return {
        "id": p.id, "title": p.title, "stage": p.stage, "idea": p.idea, "research": p.research,
        "summary": p.summary, "db_proposal": p.db_proposal, "db_reason": p.db_reason, "db_choice": p.db_choice,
        "stack_notes": p.stack_notes, "research_competitors": p.research_competitors, "copied_from": p.copied_from, "copied_at": iso(p.copied_at),
        "created_at": iso(p.created_at), "updated_at": iso(p.updated_at),
        "job": {"status": p.job_status, "label": p.job_label, "error": p.job_error},
        "messages": [
            {"id": m.id, "role": m.role, "author_name": m.author_name, "content": m.content, "created_at": iso(m.created_at)}
            for m in p.messages
        ],
        "features": [planner.feature_dict(f) for f in p.features],
        "documents": [
            {
                "kind": d.kind, "filename": FILENAMES.get(d.kind, d.kind), "version": d.current_version,
                "hand_edited": d.hand_edited, "outdated": d.outdated, "updated_at": iso(d.updated_at),
            }
            for d in docs
        ],
        "deploy_config": deploy,
    }


def _idle(p: Project) -> None:
    if p.job_status == "running":
        raise HTTPException(409, "The AI is working on this project. Please wait until it finishes.")


def _need_stage(p: Project, stage: str, msg: str) -> None:
    if stage_index(p.stage) < stage_index(stage):
        raise HTTPException(400, msg)


# ------------------------------------------------------------------ list / create / open

class CreateIn(BaseModel):
    title: str = Field(default="", max_length=200)
    idea: str = Field(default="", max_length=6000)
    research_competitors: bool = False


@router.get("/config")
async def public_config(_: User = Depends(current_user)):
    from ..config import get_settings

    s = get_settings()
    return {"model": s.llm_model, "context_tokens": s.llm_context_tokens, "output_tokens": s.llm_output_tokens, "web_search": s.llm_web_search}


@router.get("/projects")
async def list_projects(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Project).where(Project.owner_id == user.id).order_by(Project.updated_at.desc()))
    return [
        {"id": p.id, "title": p.title, "stage": p.stage, "updated_at": iso(p.updated_at),
         "copied_from": p.copied_from, "job_status": p.job_status}
        for p in rows
    ]


@router.post("/projects")
async def create_project(data: CreateIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = Project(owner_id=user.id, title=data.title.strip() or "Untitled project", idea=data.idea.strip(),
                research_competitors=data.research_competitors)
    db.add(p)
    db.commit()
    return detail(db, p)


@router.get("/projects/{project_id}")
async def get_project(p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    return detail(db, p)


class PatchIn(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    stack_notes: str | None = Field(default=None, max_length=4000)
    db_choice: str | None = None
    research_competitors: bool | None = None


@router.patch("/projects/{project_id}")
async def patch_project(data: PatchIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    stack_changed = False
    if data.title is not None and data.title.strip():
        p.title = data.title.strip()
    if data.research_competitors is not None:
        _idle(p)
        p.research_competitors = data.research_competitors
    if data.stack_notes is not None and data.stack_notes.strip() != p.stack_notes.strip():
        p.stack_notes = data.stack_notes.strip()
        stack_changed = True
    if data.db_choice is not None:
        if data.db_choice not in ("", "sqlite", "postgres"):
            raise HTTPException(400, "Database choice must be sqlite or postgres.")
        if data.db_choice != p.db_choice:
            p.db_choice = data.db_choice
            stack_changed = True
    db.commit()
    if stack_changed:
        docsvc.mark_outdated(db, p.id, "stack")
    return detail(db, p)


@router.delete("/projects/{project_id}")
async def delete_project(p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    db.delete(p)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ sharing = copying

class ShareIn(BaseModel):
    email: str


@router.post("/projects/{project_id}/share")
async def share_project(data: ShareIn, p: Project = Depends(owned_project), me: User = Depends(current_user), db: Session = Depends(get_db)):
    """The other person gets their own independent copy. Nothing they change reaches the original."""
    _idle(p)
    target = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if target is None or not target.is_active:
        raise HTTPException(404, "There is no active user with that email.")
    if target.id == me.id:
        raise HTTPException(400, "This project is already yours.")
    copy = Project(
        owner_id=target.id, title=p.title, stage=p.stage, idea=p.idea, research=p.research, memory=p.memory,
        summary=p.summary, db_proposal=p.db_proposal, db_reason=p.db_reason, db_choice=p.db_choice,
        stack_notes=p.stack_notes, deploy_config=p.deploy_config, research_competitors=p.research_competitors, code_counter=p.code_counter,
        copied_from=me.name or me.email, copied_at=datetime.now(timezone.utc),
    )
    db.add(copy)
    db.flush()
    for m in p.messages:
        db.add(Message(project_id=copy.id, role=m.role, author_name=m.author_name, content=m.content,
                       in_context=m.in_context, created_at=m.created_at))
    for f in p.features:
        db.add(Feature(project_id=copy.id, code=f.code, module=f.module, name=f.name, description=f.description,
                       source=f.source, source_ref=f.source_ref, position=f.position, details=f.details, scenarios=f.scenarios))
    for d in db.scalars(select(Document).where(Document.project_id == p.id)):
        nd = Document(project_id=copy.id, kind=d.kind, content=d.content, current_version=d.current_version,
                      hand_edited=d.hand_edited, outdated=d.outdated)
        db.add(nd)
        db.flush()
        for v in d.versions:
            db.add(DocumentVersion(document_id=nd.id, version=v.version, content=v.content, reason=v.reason, created_at=v.created_at))
    db.commit()
    return {"ok": True, "shared_with": target.email}


# ------------------------------------------------------------------ stage 1: idea and research

class IdeaIn(BaseModel):
    idea: str = Field(min_length=1, max_length=6000)


@router.post("/projects/{project_id}/idea")
async def set_idea(data: IdeaIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    idea = data.idea.strip()
    changed = idea != p.idea.strip()
    p.idea = idea
    if p.title in ("", "Untitled project"):
        p.title = title_from_idea(idea)
    db.commit()
    if changed:
        docsvc.mark_outdated(db, p.id, "idea")
    return detail(db, p)


@router.post("/projects/{project_id}/research")
async def run_research(p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    if len(p.idea.strip()) < 15:
        raise HTTPException(400, "Please describe your idea in a little more detail first (at least a sentence).")
    start_job(db, p, "Starting research", planner.run_research)
    return detail(db, p)


# ------------------------------------------------------------------ stage 2: discussion

class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=4000)
    suggested: bool = False  # the text is the AI's suggested reply, sent without any change


@router.post("/projects/{project_id}/messages")
async def post_message(data: MessageIn, p: Project = Depends(owned_project), user: User = Depends(current_user), db: Session = Depends(get_db)):
    _idle(p)
    if stage_index(p.stage) < stage_index("discuss") or not p.research:
        raise HTTPException(400, "Run the research first, then we can discuss the idea.")
    db.add(Message(project_id=p.id, role="user", author_name=user.name or user.email, content=data.content.strip(), ai_suggested=data.suggested))
    db.commit()
    start_job(db, p, "Thinking about your message", planner.reply)
    return detail(db, p)


async def _write_suggestion(pid: int, message_id: int, state: dict) -> None:
    try:
        text, proposal = await planner.suggest_reply(pid, message_id)
        state["text"], state["proposal"], state["status"] = text, proposal, ("ready" if text else "failed")
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001  (a suggestion is optional: never show an error for it)
        state["status"] = "failed"


@router.get("/projects/{project_id}/suggestion")
async def get_suggestion(p: Project = Depends(owned_project)):
    return suggestions.view(p.id)


@router.post("/projects/{project_id}/suggestion")
async def make_suggestion(p: Project = Depends(owned_project)):
    """Starts a suggested reply to the AI's last message (if there is one and the AI is free)."""
    last = next((m for m in reversed(p.messages) if m.role == "assistant"), None)
    if not last or p.job_status == "running" or p.messages[-1].role != "assistant":
        return {"status": "none", "text": "", "message_id": None}
    cur = suggestions.get(p.id)
    if cur and cur["message_id"] == last.id and cur["status"] in ("working", "ready"):
        return suggestions.view(p.id)
    suggestions.cancel(p.id)
    state = suggestions.put(p.id, last.id, None)
    state["task"] = asyncio.get_running_loop().create_task(_write_suggestion(p.id, last.id, state))
    return suggestions.view(p.id)


@router.delete("/projects/{project_id}/suggestion")
async def drop_suggestion(p: Project = Depends(owned_project)):
    suggestions.cancel(p.id)
    return {"status": "none", "text": "", "message_id": None}


# ------------------------------------------------------------------ stage 3: shared understanding

@router.post("/projects/{project_id}/align/start")
async def align_start(p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _need_stage(p, "discuss", "Run the research and discuss the idea first.")
    if not any(m.role == "user" for m in p.messages):
        raise HTTPException(400, "Tell me a little more about the idea in the chat first.")
    start_job(db, p, "Writing our shared understanding", planner.write_understanding)
    return detail(db, p)


class SummaryIn(BaseModel):
    summary: str = Field(min_length=10, max_length=8000)


@router.post("/projects/{project_id}/align/confirm")
async def align_confirm(data: SummaryIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    _need_stage(p, "align", "Write the shared understanding first.")
    changed = data.summary.strip() != p.summary.strip()
    p.summary = data.summary.strip()
    if stage_index(p.stage) < stage_index("features"):
        p.stage = "features"
    db.commit()
    if changed:
        docsvc.mark_outdated(db, p.id, "understanding")
    return detail(db, p)


class StageIn(BaseModel):
    stage: str


@router.post("/projects/{project_id}/stage")
async def go_back(data: StageIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    """Move back to an earlier stage (for example to keep discussing). Nothing is deleted."""
    _idle(p)
    if data.stage not in STAGES or stage_index(data.stage) > stage_index(p.stage):
        raise HTTPException(400, "You can only go back to a stage you have already reached.")
    p.stage = data.stage
    db.commit()
    return detail(db, p)


# ------------------------------------------------------------------ stage 4: features

class FrameIn(BaseModel):
    replace: bool = False


@router.post("/projects/{project_id}/features/frame")
async def frame_features(data: FrameIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _need_stage(p, "align", "Confirm the shared understanding first.")
    if p.features and not data.replace:
        raise HTTPException(409, "There is already a feature list. Frame again only if you want to replace it.")
    start_job(db, p, "Framing the features", _frame_and_flag)
    return detail(db, p)


async def _frame_and_flag(db: Session, pid: int, ctx) -> None:
    await planner.frame_features(db, pid, ctx)
    docsvc.mark_outdated(db, pid, "features")


class FeatureIn(BaseModel):
    module: str = Field(default="General", max_length=100)
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=600)
    source: str = "user"


class FeaturePatch(BaseModel):
    module: str | None = Field(default=None, max_length=100)
    name: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=600)
    source: str | None = None


def _feature_or_404(db: Session, p: Project, fid: int) -> Feature:
    f = db.get(Feature, fid)
    if f is None or f.project_id != p.id:
        raise HTTPException(404, "Feature not found.")
    return f


@router.post("/projects/{project_id}/features")
async def add_feature(data: FeatureIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    _need_stage(p, "features", "Confirm the shared understanding first.")
    if data.source not in ("user", "ai"):
        raise HTTPException(400, "Source must be user or ai.")
    f = Feature(
        project_id=p.id, module=data.module.strip() or "General", name=data.name.strip(), description=data.description.strip(),
        source=data.source, source_ref="Added by the user" if data.source == "user" else "AI suggestion",
        position=len(p.features), code=planner.next_code(p, list(p.features)),
    )
    db.add(f)
    db.commit()
    docsvc.mark_outdated(db, p.id, "features")
    return detail(db, p)


@router.patch("/projects/{project_id}/features/{fid}")
async def edit_feature(fid: int, data: FeaturePatch, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    f = _feature_or_404(db, p, fid)
    if data.module is not None:
        f.module = data.module.strip() or "General"
    if data.name is not None and data.name.strip():
        f.name = data.name.strip()
    if data.description is not None:
        f.description = data.description.strip()
    if data.source is not None:
        if data.source not in ("user", "ai"):
            raise HTTPException(400, "Source must be user or ai.")
        f.source = data.source
        f.source_ref = "Set by the user" if data.source == "user" else "AI suggestion"
    f.details = ""  # the requirement text must be rewritten for the changed feature
    f.scenarios = ""
    db.commit()
    docsvc.mark_outdated(db, p.id, "features")
    return detail(db, p)


@router.delete("/projects/{project_id}/features/{fid}")
async def delete_feature(fid: int, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    f = _feature_or_404(db, p, fid)
    db.delete(f)
    db.commit()
    docsvc.mark_outdated(db, p.id, "features")
    return detail(db, p)


@router.post("/projects/{project_id}/features/confirm")
async def confirm_features(p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    _need_stage(p, "features", "Confirm the shared understanding first.")
    if not p.features:
        raise HTTPException(400, "Add at least one feature first.")
    start_job(db, p, "Checking which database fits", planner.propose_database)
    return detail(db, p)


# ------------------------------------------------------------------ stage 5: documents

class GenerateIn(BaseModel):
    kinds: list[str] | None = None  # None = all five
    only_outdated: bool = False  # regenerate what is out of date or missing
    overwrite_edited: bool = False


def _db_decided(p: Project) -> bool:
    return bool(p.db_choice) or p.db_proposal != "postgres"


@router.post("/projects/{project_id}/documents/generate")
async def generate_documents(data: GenerateIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    _need_stage(p, "documents", "Confirm the feature list first.")
    if not p.features:
        raise HTTPException(400, "There are no features to write documents for.")
    if not _db_decided(p):
        raise HTTPException(400, "The AI proposed Postgres for this project. Confirm or change the database choice first.")
    have = {d.kind: d for d in db.scalars(select(Document).where(Document.project_id == p.id))}
    if data.only_outdated:
        kinds = [k for k in DOC_KINDS if k not in have or have[k].outdated]
    else:
        kinds = [k for k in (data.kinds or DOC_KINDS) if k in DOC_KINDS]
    if not kinds:
        raise HTTPException(400, "Everything is already up to date.")
    edited = [k for k in kinds if k in have and have[k].hand_edited]
    if edited and not data.overwrite_edited:
        raise HTTPException(409, {"code": "hand_edited", "kinds": edited,
                                  "message": "You edited these by hand: " + ", ".join(FILENAMES[k] for k in edited) +
                                             ". Regenerating replaces them. The earlier versions stay in the history."})
    start_job(db, p, "Writing documents", docsvc.generate_documents, kinds)
    return detail(db, p)


def _doc_or_404(db: Session, p: Project, kind: str) -> Document:
    kind = kind.upper()
    d = docsvc.get_doc(db, p.id, kind)
    if d is None:
        raise HTTPException(404, "This document has not been written yet.")
    return d


def _doc_out(d: Document) -> dict:
    return {
        "kind": d.kind, "filename": FILENAMES.get(d.kind, d.kind), "content": d.content, "version": d.current_version,
        "hand_edited": d.hand_edited, "outdated": d.outdated,
        "versions": [{"version": v.version, "reason": v.reason, "created_at": iso(v.created_at), "size": len(v.content)} for v in d.versions][::-1],
    }


@router.get("/projects/{project_id}/documents/{kind}")
async def get_document(kind: str, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    return _doc_out(_doc_or_404(db, p, kind))


class DocIn(BaseModel):
    content: str = Field(max_length=200000)


@router.put("/projects/{project_id}/documents/{kind}")
async def edit_document(kind: str, data: DocIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    d = _doc_or_404(db, p, kind)
    if data.content == d.content:
        return _doc_out(d)
    docsvc.save_document(db, p.id, d.kind, data.content, "edited")
    return _doc_out(_doc_or_404(db, p, kind))


@router.get("/projects/{project_id}/documents/{kind}/versions/{version}")
async def get_version(kind: str, version: int, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    d = _doc_or_404(db, p, kind)
    v = next((x for x in d.versions if x.version == version), None)
    if v is None:
        raise HTTPException(404, "That version does not exist.")
    return {"version": v.version, "reason": v.reason, "content": v.content, "created_at": iso(v.created_at)}


class RestoreIn(BaseModel):
    version: int


@router.post("/projects/{project_id}/documents/{kind}/restore")
async def restore_version(kind: str, data: RestoreIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    d = _doc_or_404(db, p, kind)
    v = next((x for x in d.versions if x.version == data.version), None)
    if v is None:
        raise HTTPException(404, "That version does not exist.")
    docsvc.save_document(db, p.id, d.kind, v.content, "restored")
    d = _doc_or_404(db, p, kind)
    d.hand_edited = True  # a restored copy is a human choice; do not overwrite it silently
    db.commit()
    return _doc_out(d)


@router.get("/projects/{project_id}/export")
async def export_zip(p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for d in db.scalars(select(Document).where(Document.project_id == p.id)):
            if d.kind == "AI":
                path = "AI.md"
            elif d.kind == DEPLOY_KIND:
                if d.outdated:
                    continue  # never bundle a script written for a different database
                path = "deploy.sh"
            else:
                path = f"docs/{FILENAMES[d.kind]}"
            info = zipfile.ZipInfo(path)
            info.external_attr = (0o755 if d.kind == DEPLOY_KIND else 0o644) << 16
            z.writestr(info, d.content.replace("\r\n", "\n"))
    name = "".join(c if c.isalnum() else "-" for c in p.title.lower()).strip("-") or "project"
    return Response(buf.getvalue(), media_type="application/zip", headers={"Content-Disposition": f'attachment; filename="{name}-planning.zip"'})


# ------------------------------------------------------------------ stage 6: deploy.sh

@router.get("/deploy/fields")
async def deploy_fields(_: User = Depends(current_user)):
    return DEPLOY_FIELDS


class DeployIn(BaseModel):
    config: dict[str, str]


@router.put("/projects/{project_id}/deploy-config")
async def save_deploy_config(data: DeployIn, p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    allowed = {f["key"] for f in DEPLOY_FIELDS}
    cfg = {k: str(v).strip() for k, v in data.config.items() if k in allowed}
    bad = invalid_fields(cfg)
    if bad:
        raise HTTPException(400, f"These values are not valid: {', '.join(bad)}")
    p.deploy_config = json.dumps(cfg)
    db.commit()
    return detail(db, p)


@router.post("/projects/{project_id}/deploy/generate")
async def generate_deploy(p: Project = Depends(owned_project), db: Session = Depends(get_db)):
    _idle(p)
    if not docsvc.all_docs_exist(db, p.id):
        raise HTTPException(400, "Write all five planning documents first. The deploy script is the last step.")
    try:
        cfg = json.loads(p.deploy_config or "{}")
    except ValueError:
        cfg = {}
    missing = missing_fields(cfg, p.db_choice or "sqlite")
    if missing:
        raise HTTPException(400, {"code": "missing", "fields": missing,
                                  "message": "I still need: " + ", ".join(next(f["label"] for f in DEPLOY_FIELDS if f["key"] == k) for k in missing)})
    script = render_deploy_script(p.title, cfg)
    docsvc.save_document(db, p.id, DEPLOY_KIND, script, "generated")
    if stage_index(p.stage) < stage_index("deploy"):
        p.stage = "deploy"
    db.commit()
    return detail(db, p)


__all__ = ["router"]
_ = llm  # keep the import explicit for readers: all AI access goes through services.llm
