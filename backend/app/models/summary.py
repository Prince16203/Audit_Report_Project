import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class AuditSummary(Base):
    """The executive summary of one audit: drafted by the AI, edited by a person, then approved."""
    __tablename__ = "audit_summaries"
    __table_args__ = (
        UniqueConstraint("audit_id", name="uq_summary_audit"),
        CheckConstraint("status IN ('draft','approved')", name="ck_summary_status"),
        {"schema": "core"},
    )
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.organizations.id"))
    audit_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("core.audits.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(16), default="draft")
    content: Mapped[dict] = mapped_column(JSONB)  # the text people see and edit
    generated_content: Mapped[dict] = mapped_column(JSONB)  # what the AI originally returned
    model: Mapped[str] = mapped_column(String(100))
    facts_checksum: Mapped[str] = mapped_column(String(64))  # data the draft was written from
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))