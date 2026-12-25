from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class Positive(BaseModel):
    title: str = Field(min_length=1, max_length=150)
    detail: str = Field(min_length=1, max_length=800)


class Improvement(BaseModel):
    area: str = Field(min_length=1, max_length=150)
    detail: str = Field(min_length=1, max_length=1000)
    priority: Literal["high", "medium", "low"]


class SummaryContent(BaseModel):
    """The fixed structure of every executive summary."""
    overview: str = Field(min_length=1, max_length=2000)
    positives: list[Positive] = Field(max_length=10)
    improvements: list[Improvement] = Field(max_length=15)
    conclusion: str = Field(min_length=1, max_length=2000)


class SummaryOut(BaseModel):
    status: Literal["draft", "approved"]
    content: SummaryContent
    edited: bool
    model: str
    generated_at: datetime
    updated_at: datetime
    approved_at: datetime | None
    approved_by: str | None  # email
    stale: bool  # scores or findings changed after the draft was written
    number_warnings: list[str]  # figures in the text that are not in the audit data


class ApproveIn(BaseModel):
    confirm_stale: bool = False