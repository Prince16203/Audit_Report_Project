import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import CurrentUser, ensure_role, get_current_user
from app.models import ActivityLog, Audit, EnvResponse, HsResponse
from app.schemas.audit import (AuditCreate, AuditOut, BandOut, CheckpointOut, ChecklistOut,
                               ClauseOut, ClauseScoreOut, ResponseIn, ResponseOut, ScoreOut)
from app.services.scoring import Status, band_for, load_config, score_audit
from app.services.templates import checkpoint_count, latest_template

router = APIRouter(prefix="/audits", tags=["audits"])

RESPONSE_MODELS = {"env": EnvResponse, "hs": HsResponse}
READ_ROLES = {"admin", "auditor", "auditee", "viewer"}
WRITE_ROLES = {"admin", "auditor"}


def get_audit(db: Session, user: CurrentUser, audit_id: uuid.UUID) -> Audit:
    audit = db.scalar(select(Audit).where(Audit.id == audit_id, Audit.org_id == user.org_id))
    if audit is None:
        raise HTTPException(status_code=404, detail="Audit not found")
    ensure_role(user, audit.module, READ_ROLES)
    return audit


def load_answers(db: Session, audit: Audit) -> dict:
    model = RESPONSE_MODELS[audit.module]
    rows = db.scalars(select(model).where(model.audit_id == audit.id)).all()
    return {(r.clause_no, r.checkpoint_no): r for r in rows}


@router.post("", response_model=AuditOut, status_code=201)
def create_audit(
    body: AuditCreate,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    ensure_role(user, body.module, WRITE_ROLES)
    template = latest_template(db, user.org_id, body.module)
    audit = Audit(
        org_id=user.org_id,
        template_version_id=template.id,
        module=body.module,
        title=body.title,
        period_label=body.period_label,
        audit_date=body.audit_date,
        created_by=user.id,
    )
    db.add(audit)
    db.flush()
    db.add(ActivityLog(org_id=user.org_id, user_id=user.id, action="audit.create",
                       entity="audit", entity_id=str(audit.id), detail={"module": body.module}))
    db.commit()
    db.refresh(audit)
    return AuditOut.model_validate(audit)


@router.get("", response_model=list[AuditOut])
def list_audits(
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    modules = list(user.roles)
    if not modules:
        return []
    stmt = (select(Audit)
            .where(Audit.org_id == user.org_id, Audit.module.in_(modules))
            .order_by(Audit.created_at.desc()))
    return [AuditOut.model_validate(a) for a in db.scalars(stmt).all()]


@router.get("/{audit_id}", response_model=ChecklistOut)
def get_checklist(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    audit = get_audit(db, user, audit_id)
    answers = load_answers(db, audit)
    clauses = []
    for c in audit.template.content["clauses"]:
        cps = []
        for i, cp in enumerate(c["checkpoints"], start=1):
            r = answers.get((c["no"], i))
            cps.append(CheckpointOut(
                no=i, text=cp["text"],
                status=r.status if r else None,
                finding=r.finding if r else None,
                documents=r.documents if r else None,
            ))
        clauses.append(ClauseOut(no=c["no"], name=c["name"], ref=c["ref"], checkpoints=cps))
    return ChecklistOut(audit=AuditOut.model_validate(audit), clauses=clauses)


@router.put("/{audit_id}/responses", response_model=ResponseOut)
def save_response(
    audit_id: uuid.UUID,
    body: ResponseIn,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    audit = get_audit(db, user, audit_id)
    ensure_role(user, audit.module, WRITE_ROLES)
    if audit.status == "final":
        raise HTTPException(status_code=409, detail="Audit is final and cannot be edited")

    n = checkpoint_count(audit.template.content, body.clause_no)
    if n is None:
        raise HTTPException(status_code=404, detail=f"Unknown clause {body.clause_no}")
    if body.checkpoint_no > n:
        raise HTTPException(status_code=404, detail=f"Clause {body.clause_no} has only {n} checkpoints")

    model = RESPONSE_MODELS[audit.module]
    stmt = pg_insert(model).values(
        org_id=user.org_id, audit_id=audit.id,
        clause_no=body.clause_no, checkpoint_no=body.checkpoint_no,
        status=body.status, finding=body.finding, documents=body.documents,
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[model.audit_id, model.clause_no, model.checkpoint_no],
        set_={
            "status": stmt.excluded.status,
            "finding": stmt.excluded.finding,
            "documents": stmt.excluded.documents,
            "updated_at": func.now(),
        },
    ).returning(model.clause_no, model.checkpoint_no, model.status, model.finding, model.documents)
    row = db.execute(stmt).one()
    db.add(ActivityLog(
        org_id=user.org_id, user_id=user.id, action="response.save",
        entity=f"{audit.module}.response", entity_id=str(audit.id),
        detail={"clause_no": body.clause_no, "checkpoint_no": body.checkpoint_no,
                "status": body.status},
    ))
    db.commit()
    return ResponseOut(clause_no=row.clause_no, checkpoint_no=row.checkpoint_no,
                       status=row.status, finding=row.finding, documents=row.documents)


@router.get("/{audit_id}/score", response_model=ScoreOut)
def get_score(
    audit_id: uuid.UUID,
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """Live score. Checkpoints with no saved answer are left out of the score and
    reported as `unanswered`."""
    audit = get_audit(db, user, audit_id)
    cfg = load_config(audit.module)
    answers = load_answers(db, audit)

    template_clauses = audit.template.content["clauses"]
    statuses: dict[str, list[Status]] = {}
    unanswered = 0
    for c in template_clauses:
        sts = []
        for i, _ in enumerate(c["checkpoints"], start=1):
            r = answers.get((c["no"], i))
            if r is None:
                unanswered += 1
            else:
                sts.append(Status(r.status))
        statuses[str(c["no"])] = sts

    result = score_audit(statuses, cfg)

    def band(pct):
        b = band_for(pct, cfg)
        return BandOut(label=b["label"], color=b["color"]) if b else None

    clause_out = []
    for c in template_clauses:
        cs = result.clauses[str(c["no"])]
        clause_out.append(ClauseScoreOut(
            no=c["no"], name=c["name"], ref=c["ref"], score=cs.score,
            max_score=cs.max_score, pct=cs.pct, band=band(cs.pct),
        ))
    counts = {s.value: result.counts.get(s, 0) for s in Status}
    return ScoreOut(
        audit_id=audit.id, module=audit.module,
        total_score=result.total_score, total_max=result.total_max,
        pct=result.pct, band=band(result.pct), counts=counts,
        answered=sum(counts.values()), unanswered=unanswered, clauses=clause_out,
    )