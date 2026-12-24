import uuid
from datetime import date, datetime

from sqlalchemy import (BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Integer,
                        String, UniqueConstraint, func)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

CORE = {"schema": "core"}


class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = CORE
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    __table_args__ = CORE
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.organizations.id"))
    auth_sub: Mapped[str] = mapped_column(String(200), unique=True)  # id from the auth provider
    email: Mapped[str] = mapped_column(String(320))
    full_name: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Membership(Base):
    """Role of a user in one module. A user may be auditor in env and viewer in hs."""
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("user_id", "module", name="uq_membership_user_module"),
        CheckConstraint("module IN ('env','hs')", name="ck_membership_module"),
        CheckConstraint("role IN ('admin','auditor','auditee','viewer')", name="ck_membership_role"),
        CORE,
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.organizations.id"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.users.id", ondelete="CASCADE"))
    module: Mapped[str] = mapped_column(String(8))
    role: Mapped[str] = mapped_column(String(16))


class TemplateVersion(Base):
    """One version of a module's checklist (clauses and checkpoints) for one organization.
    An audit stays tied to the version it was created from."""
    __tablename__ = "template_versions"
    __table_args__ = (
        UniqueConstraint("org_id", "module", "version", name="uq_template_org_module_version"),
        UniqueConstraint("org_id", "module", "checksum", name="uq_template_org_module_checksum"),
        CheckConstraint("module IN ('env','hs')", name="ck_template_module"),
        CORE,
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.organizations.id"))
    module: Mapped[str] = mapped_column(String(8))
    version: Mapped[int] = mapped_column(Integer)
    checksum: Mapped[str] = mapped_column(String(64))
    content: Mapped[dict] = mapped_column(JSONB)  # {"clauses": [...]}
    source_name: Mapped[str | None] = mapped_column(String(300))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Audit(Base):
    __tablename__ = "audits"
    __table_args__ = (
        CheckConstraint("module IN ('env','hs')", name="ck_audit_module"),
        CheckConstraint("status IN ('draft','in_review','final')", name="ck_audit_status"),
        CORE,
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.organizations.id"))
    module: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(300))
    period_label: Mapped[str | None] = mapped_column(String(100))
    audit_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="draft")
    template_version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.template_versions.id"))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    template: Mapped["TemplateVersion"] = relationship(lazy="joined")

    @property
    def template_version(self) -> int:
        return self.template.version


class ActivityLog(Base):
    __tablename__ = "activity_log"
    __table_args__ = CORE
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.organizations.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    action: Mapped[str] = mapped_column(String(50))
    entity: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str | None] = mapped_column(String(64))
    detail: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())