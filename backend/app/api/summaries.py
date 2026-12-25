import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.audits import WRITE_ROLES, get_audit, load_answers
from app.core.config import settings
from app.core.db import get_db
from app.core.deps import CurrentUser, ensure_role, get_current_user
from app.models import ActivityLog, Audit, AuditSummary, User
from app.schemas.summary import ApproveIn, SummaryContent, SummaryOut
from app.services.llm_summary import SummaryError, SummaryNotConfigured, generate_with_claude
from app.services.scoring import load_config
from app.services.summary_facts import build_facts, facts_checksum, number_warnings

router = APIRouter(prefix="/audits/{audit_id}/summary", tags=["summary"])

MODULE_NAMES = {"env": "Environment", "hs": "Health & Safety"}


def get_generator():
    """The function that writes summaries. Tests replace it with a fake."""
    return generate_with_claude


def _facts(db: Session, audit: Audit) -> dict:
    return build_facts(audit, load_answers(db, audit), load_config(audit.module), MODULE_NAMES[audit.module])


def _load(db: Session, audit: Audit) -> AuditSummary | None:
    return db.scalar(select(AuditSummary).where(AuditSummary.audit_id == audit.id))


def _out(db: Session, audit: Audit, row: AuditSummary) -> SummaryOut:
    facts = _facts(db, audit)
    approver = db.get(User, row.approved_by) if row.approved_by else None
    return SummaryOut(
        status=row.status,
        content=SummaryContent.model_validate(row.content),
        edited=row.edited,
        model=row.model,
        generated_at=row.generated_at,
        updated_at=row.updated_at,
        approved_at=row.approved_at,
        approved_by=approver.email if approver else None,
        stale=facts_checksum(facts) != row.facts_checksum,
        number_warnings=number_warnings(row.content, facts),
    )


def _log(db: Session, user: CurrentUser, action: str, audit: Audit, detail: dict | None = None) -> None:
    db.add(ActivityLog(org_id=user.org_id, user_id=user.id, action=action, entity="summary",
                       entity_id=str(audit.id), detail=detail))


def _writable(db: Session, user: CurrentUser, audit_id: uuid.UUID) -> tuple[Audit, AuditSummary | None]:
    audit = get_audit(db, user, audit_id)
    ensure_role(user, audit.module, WRITE_ROLES)
    return audit, _load(db, audit)


@router.get("", response_model=SummaryOut | None)
def get_summary(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """The summary, or null. People without edit rights only see an approved one."""
    audit = get_audit(db, user, audit_id)
    row = _load(db, audit)
    if row is None:
        return None
    if row.status != "approved" and user.roles.get(audit.module) not in WRITE_ROLES:
        return None
    return _out(db, audit, row)


@router.post("/generate", response_model=SummaryOut)
def generate_summary(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
    generator=Depends(get_generator),
):
    audit, row = _writable(db, user, audit_id)
    now = datetime.now(timezone.utc)
    if row is not None:
        if row.status == "approved":
            raise HTTPException(status_code=409, detail="The summary is approved. Reopen it before regenerating.")
        wait = settings.summary_min_interval_seconds - (now - row.generated_at).total_seconds()
        if wait > 0:
            raise HTTPException(status_code=429, detail=f"Please wait {int(wait) + 1} seconds before generating again.")

    facts = _facts(db, audit)
    if facts["answered"] == 0:
        raise HTTPException(status_code=422, detail="Answer some checkpoints before generating a summary.")

    try:
        content, model = generator(facts, MODULE_NAMES[audit.module])
    except SummaryNotConfigured as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except SummaryError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    checksum = facts_checksum(facts)
    if row is None:
        row = AuditSummary(org_id=user.org_id, audit_id=audit.id, status="draft", content=content,
                           generated_content=content, model=model, facts_checksum=checksum,
                           edited=False, generated_at=now, updated_by=user.id)
        db.add(row)
    else:
        row.content, row.generated_content = content, content
        row.model, row.facts_checksum, row.edited = model, checksum, False
        row.generated_at, row.updated_by = now, user.id
    _log(db, user, "summary.generate", audit, {"model": model})
    db.commit()
    db.refresh(row)
    return _out(db, audit, row)


@router.put("", response_model=SummaryOut)
def save_summary(
    audit_id: uuid.UUID,
    body: SummaryContent,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    audit, row = _writable(db, user, audit_id)
    if row is None:
        raise HTTPException(status_code=404, detail="There is no summary to edit. Generate one first.")
    if row.status == "approved":
        raise HTTPException(status_code=409, detail="The summary is approved. Reopen it to edit.")
    row.content = body.model_dump()
    row.edited = True
    row.updated_by = user.id
    _log(db, user, "summary.edit", audit)
    db.commit()
    db.refresh(row)
    return _out(db, audit, row)


@router.post("/approve", response_model=SummaryOut)
def approve_summary(
    audit_id: uuid.UUID,
    body: ApproveIn,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    audit, row = _writable(db, user, audit_id)
    if row is None:
        raise HTTPException(status_code=404, detail="There is no summary to approve.")
    if row.status == "approved":
        raise HTTPException(status_code=409, detail="The summary is already approved.")
    stale = facts_checksum(_facts(db, audit)) != row.facts_checksum
    if stale and not body.confirm_stale:
        raise HTTPException(
            status_code=409,
            detail="Scores changed since this summary was generated. Regenerate it, or confirm to approve anyway.",
        )
    row.status = "approved"
    row.approved_by = user.id
    row.approved_at = datetime.now(timezone.utc)
    _log(db, user, "summary.approve", audit, {"stale_confirmed": stale})
    db.commit()
    db.refresh(row)
    return _out(db, audit, row)


@router.post("/reopen", response_model=SummaryOut)
def reopen_summary(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    audit, row = _writable(db, user, audit_id)
    if row is None or row.status != "approved":
        raise HTTPException(status_code=409, detail="Only an approved summary can be reopened.")
    row.status = "draft"
    row.approved_by = None
    row.approved_at = None
    row.updated_by = user.id
    _log(db, user, "summary.reopen", audit)
    db.commit()
    db.refresh(row)
    return _out(db, audit, row)