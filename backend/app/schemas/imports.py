from pydantic import BaseModel

from app.schemas.audit import BandOut


class TemplateDiffOut(BaseModel):
    added_clauses: list[str]
    removed_clauses: list[str]
    renamed_clauses: list[str]
    checkpoint_count_changes: list[str]
    changed_checkpoint_texts: int


class ImportPreviewOut(BaseModel):
    sheet: str | None
    clauses: int
    checkpoints: int
    answered: int
    unanswered: int
    counts: dict[str, int]
    total_score: int
    total_max: int
    pct: float | None
    band: BandOut | None
    matches_version: int | None  # checklist identical to this existing version
    latest_version: int
    requires_new_version: bool
    diff: TemplateDiffOut | None  # difference from the latest version
    errors: list[str]
    warnings: list[str]
    can_import: bool