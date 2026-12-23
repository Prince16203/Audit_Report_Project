import uuid
from datetime import datetime

from sqlalchemy import (BigInteger, CheckConstraint, DateTime, ForeignKeyConstraint,
                        Integer, String, Text, UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ResponseMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID]
    audit_id: Mapped[uuid.UUID]
    clause_no: Mapped[int] = mapped_column(Integer)
    checkpoint_no: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(16))
    finding: Mapped[str | None] = mapped_column(Text)
    documents: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class EvidenceMixin:
    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    org_id: Mapped[uuid.UUID]
    response_id: Mapped[uuid.UUID]
    object_key: Mapped[str] = mapped_column(String(500))
    filename: Mapped[str] = mapped_column(String(300))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


def _response_args(s: str):
    return (
        ForeignKeyConstraint(["org_id"], ["core.organizations.id"]),
        ForeignKeyConstraint(["audit_id"], ["core.audits.id"], ondelete="CASCADE"),
        UniqueConstraint("audit_id", "clause_no", "checkpoint_no", name=f"uq_{s}_response"),
        CheckConstraint("status IN ('FULL','PARTIAL','NOT_COMPLIED','NA')", name=f"ck_{s}_status"),
        {"schema": s},
    )


def _evidence_args(s: str):
    return (
        ForeignKeyConstraint(["org_id"], ["core.organizations.id"]),
        ForeignKeyConstraint(["response_id"], [f"{s}.responses.id"], ondelete="CASCADE"),
        {"schema": s},
    )


class EnvResponse(ResponseMixin, Base):
    __tablename__ = "responses"
    __table_args__ = _response_args("env")


class EnvEvidence(EvidenceMixin, Base):
    __tablename__ = "evidence"
    __table_args__ = _evidence_args("env")


class HsResponse(ResponseMixin, Base):
    __tablename__ = "responses"
    __table_args__ = _response_args("hs")


class HsEvidence(EvidenceMixin, Base):
    __tablename__ = "evidence"
    __table_args__ = _evidence_args("hs")