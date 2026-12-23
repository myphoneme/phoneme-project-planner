"""Database tables."""
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# Order in which a project moves forward.
STAGES = ["idea", "discuss", "align", "features", "documents", "deploy"]
DOC_KINDS = ["PROJECT", "PRD", "TECHNICAL", "TESTING", "AI"]  # generation order
DEPLOY_KIND = "DEPLOY"
FILENAMES = {
    "PROJECT": "PROJECT.md",
    "PRD": "PRD.md",
    "TECHNICAL": "TECHNICAL.md",
    "TESTING": "TESTING.md",
    "AI": "AI.md",
    "DEPLOY": "deploy.sh",
}


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120), default="")
    password_hash: Mapped[str] = mapped_column(String(255), default="")  # empty until the user sets it
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmailToken(Base):
    """One-time links for setting or resetting a password."""

    __tablename__ = "email_tokens"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    purpose: Mapped[str] = mapped_column(String(20))  # setup | reset
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="Untitled project")
    stage: Mapped[str] = mapped_column(String(20), default="idea")
    idea: Mapped[str] = mapped_column(Text, default="")
    research: Mapped[str] = mapped_column(Text, default="")  # markdown
    memory: Mapped[str] = mapped_column(Text, default="")  # rolling summary of older chat
    summary: Mapped[str] = mapped_column(Text, default="")  # the agreed understanding
    db_proposal: Mapped[str] = mapped_column(String(20), default="")  # sqlite | postgres (AI proposal)
    db_reason: Mapped[str] = mapped_column(Text, default="")
    db_choice: Mapped[str] = mapped_column(String(20), default="")  # user's decision
    stack_notes: Mapped[str] = mapped_column(Text, default="")  # user overrides of the default stack
    deploy_config: Mapped[str] = mapped_column(Text, default="{}")  # JSON
    code_counter: Mapped[int] = mapped_column(Integer, default=0)  # highest requirement number ever given out; never goes down
    research_competitors: Mapped[bool] = mapped_column(Boolean, default=False)  # look at competitors? off for internal tools
    copied_from: Mapped[str] = mapped_column(String(255), default="")
    copied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    job_status: Mapped[str] = mapped_column(String(10), default="idle")  # idle | running | error
    job_label: Mapped[str] = mapped_column(String(200), default="")
    job_error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    messages: Mapped[list["Message"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Message.id"
    )
    features: Mapped[list["Feature"]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Feature.position, Feature.id"
    )
    documents: Mapped[list["Document"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # user | assistant
    author_name: Mapped[str] = mapped_column(String(120), default="")
    content: Mapped[str] = mapped_column(Text)
    in_context: Mapped[bool] = mapped_column(Boolean, default=True)  # False once folded into Project.memory
    ai_suggested: Mapped[bool] = mapped_column(Boolean, default=False)  # sent exactly as the AI suggested it, so the words are not the user's own
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    project: Mapped[Project] = relationship(back_populates="messages")


class Feature(Base):
    __tablename__ = "features"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(10), default="")  # stable requirement ID, e.g. R01
    module: Mapped[str] = mapped_column(String(120), default="General")
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[str] = mapped_column(String(10), default="user")  # user | ai
    source_ref: Mapped[str] = mapped_column(String(255), default="")
    position: Mapped[int] = mapped_column(Integer, default=0)
    details: Mapped[str] = mapped_column(Text, default="")  # JSON: actor/trigger/result/rules (set by PRD)
    scenarios: Mapped[str] = mapped_column(Text, default="")  # JSON list (set by TESTING)

    project: Mapped[Project] = relationship(back_populates="features")


class Document(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    content: Mapped[str] = mapped_column(Text, default="")
    current_version: Mapped[int] = mapped_column(Integer, default=0)
    hand_edited: Mapped[bool] = mapped_column(Boolean, default=False)
    outdated: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    project: Mapped[Project] = relationship(back_populates="documents")
    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document", cascade="all, delete-orphan", order_by="DocumentVersion.version"
    )


class DocumentVersion(Base):
    __tablename__ = "document_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(String(20), default="generated")  # generated | edited | restored
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    document: Mapped[Document] = relationship(back_populates="versions")
