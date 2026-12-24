from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.audits import RESPONSE_MODELS, WRITE_ROLES
from app.core.db import get_db
from app.core.deps import CurrentUser, ensure_role, get_current_user
from app.models import ActivityLog, Audit
from app.schemas.audit import AuditOut, BandOut, Module
from app.schemas.imports import ImportPreviewOut, TemplateDiffOut
from app.services.excel_import import ParsedWorkbook, parse_workbook
from app.services.scoring import Status, band_for, load_config, score_audit
from app.services.templates import (add_version, builtin_content, checksum, diff_templates,
                                    ensure_builtin, list_versions)

router = APIRouter(prefix="/imports", tags=["imports"])

MAX_BYTES = 10 * 1024 * 1024


def read_upload(file: UploadFile) -> bytes:
    if not (file.filename or "").lower().endswith(".xlsx"):
        raise HTTPException(status_code=400, detail="Only .xlsx files are accepted")
    data = file.file.read(MAX_BYTES + 1)
    if not data:
        raise HTTPException(status_code=400, detail="The file is empty")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="The file is larger than 10 MB")
    return data


def build_preview(db: Session, user: CurrentUser, module: str, parsed: ParsedWorkbook) -> ImportPreviewOut:
    stored = list_versions(db, user.org_id, module)
    known = [(v.version, v.content) for v in stored] or [(1, builtin_content(module))]
    latest_version, latest_content = known[-1]

    clauses = parsed.content["clauses"]
    matches = None
    diff = None
    if clauses:
        new_sum = checksum(parsed.content)
        matches = next((ver for ver, content in known if checksum(content) == new_sum), None)
        if matches is None:
            diff = TemplateDiffOut(**diff_templates(latest_content, parsed.content))

    cfg = load_config(module)
    by_clause: dict[int, list[Status]] = {c["no"]: [] for c in clauses}
    for a in parsed.answers:
        by_clause[a.clause_no].append(a.status)
    result = score_audit({str(no): sts for no, sts in by_clause.items()}, cfg)
    band = band_for(result.pct, cfg)

    return ImportPreviewOut(
        sheet=parsed.sheet,
        clauses=len(clauses),
        checkpoints=sum(len(c["checkpoints"]) for c in clauses),
        answered=len(parsed.answers),
        unanswered=parsed.unanswered,
        counts={s.value: result.counts.get(s, 0) for s in Status},
        total_score=result.total_score,
        total_max=result.total_max,
        pct=result.pct,
        band=BandOut(label=band["label"], color=band["color"]) if band else None,
        matches_version=matches,
        latest_version=latest_version,
        requires_new_version=bool(clauses) and matches is None,
        diff=diff,
        errors=parsed.errors,
        warnings=parsed.warnings,
        can_import=not parsed.errors and bool(clauses),
    )


@router.post("/excel/preview", response_model=ImportPreviewOut)
def preview_excel(
    module: Module = Form(...),
    sheet: str | None = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """Check a workbook without saving anything."""
    ensure_role(user, module, WRITE_ROLES)
    parsed = parse_workbook(read_upload(file), sheet or None)
    return build_preview(db, user, module, parsed)


@router.post("/excel", response_model=AuditOut, status_code=201)
def import_excel(
    module: Module = Form(...),
    title: str = Form(..., min_length=3, max_length=300),
    period_label: str | None = Form(default=None, max_length=100),
    audit_date: date | None = Form(default=None),
    sheet: str | None = Form(default=None),
    create_new_template: bool = Form(default=False),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: CurrentUser = Depends(get_current_user),
):
    """Create an audit from a workbook: checklist, statuses, findings and documents."""
    ensure_role(user, module, WRITE_ROLES)
    filename = Path(file.filename or "upload.xlsx").name[:300]
    parsed = parse_workbook(read_upload(file), sheet or None)
    if parsed.errors:
        raise HTTPException(
            status_code=422,
            detail="The file has problems: " + " ".join(parsed.errors[:5]),
        )

    ensure_builtin(db, user.org_id, module)
    versions = list_versions(db, user.org_id, module)
    new_sum = checksum(parsed.content)
    template = next((v for v in versions if v.checksum == new_sum), None)
    created_template = False
    if template is None:
        if not create_new_template:
            raise HTTPException(
                status_code=409,
                detail=(f"This checklist differs from template version {versions[-1].version}. "
                        "Confirm to create a new template version."),
            )
        if user.roles.get(module) != "admin":
            raise HTTPException(status_code=403, detail="Only an admin can create a new template version")
        template = add_version(db, user.org_id, module, parsed.content, filename, user.id)
        created_template = True

    audit = Audit(
        org_id=user.org_id,
        module=module,
        title=title,
        period_label=period_label,
        audit_date=audit_date,
        template_version_id=template.id,
        created_by=user.id,
    )
    db.add(audit)
    db.flush()

    model = RESPONSE_MODELS[module]
    db.add_all([
        model(org_id=user.org_id, audit_id=audit.id, clause_no=a.clause_no,
              checkpoint_no=a.checkpoint_no, status=a.status.value,
              finding=a.finding, documents=a.documents)
        for a in parsed.answers
    ])
    db.add(ActivityLog(
        org_id=user.org_id, user_id=user.id, action="audit.import", entity="audit",
        entity_id=str(audit.id),
        detail={"module": module, "file": filename, "sheet": parsed.sheet,
                "template_version": template.version, "new_template": created_template,
                "answers": len(parsed.answers), "unanswered": parsed.unanswered},
    ))
    db.commit()
    db.refresh(audit)
    return AuditOut.model_validate(audit)