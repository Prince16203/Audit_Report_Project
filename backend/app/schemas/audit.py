import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Module = Literal["env", "hs"]
StatusLit = Literal["FULL", "PARTIAL", "NOT_COMPLIED", "NA"]


class AuditCreate(BaseModel):
    module: Module
    title: str = Field(min_length=3, max_length=300)
    period_label: str | None = Field(default=None, max_length=100)
    audit_date: date | None = None


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    module: str
    title: str
    period_label: str | None
    audit_date: date | None
    status: str
    template_version: int
    created_at: datetime


class ResponseIn(BaseModel):
    clause_no: int = Field(ge=1)
    checkpoint_no: int = Field(ge=1)
    status: StatusLit
    finding: str | None = Field(default=None, max_length=5000)
    documents: str | None = Field(default=None, max_length=2000)


class ResponseOut(BaseModel):
    clause_no: int
    checkpoint_no: int
    status: StatusLit
    finding: str | None
    documents: str | None


class CheckpointOut(BaseModel):
    no: int
    text: str
    status: StatusLit | None
    finding: str | None
    documents: str | None


class ClauseOut(BaseModel):
    no: int
    name: str
    ref: str
    checkpoints: list[CheckpointOut]


class ChecklistOut(BaseModel):
    audit: AuditOut
    clauses: list[ClauseOut]


class BandOut(BaseModel):
    label: str
    color: str


class ClauseScoreOut(BaseModel):
    no: int
    name: str
    ref: str
    score: int
    max_score: int
    pct: float | None
    band: BandOut | None


class ScoreOut(BaseModel):
    audit_id: uuid.UUID
    module: str
    total_score: int
    total_max: int
    pct: float | None
    band: BandOut | None
    counts: dict[str, int]
    answered: int
    unanswered: int
    clauses: list[ClauseScoreOut]