"""Checklist templates.

Each organization has numbered versions of a module's checklist in core.template_versions.
The files in app/modules/<module>/template.yaml are the built-in starting point (version 1).
"""
import hashlib
import json
import re
import uuid
from functools import lru_cache

import yaml
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import TemplateVersion
from app.services.scoring import MODULES_DIR


@lru_cache
def load_template(module: str) -> dict:
    """Raw built-in template file (includes the 'module' key)."""
    path = MODULES_DIR / module / "template.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def builtin_content(module: str) -> dict:
    return {"clauses": load_template(module)["clauses"]}


def checksum(content: dict) -> str:
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def checkpoint_count(content: dict, clause_no: int) -> int | None:
    """Number of checkpoints in a clause, or None if the clause does not exist."""
    for clause in content["clauses"]:
        if clause["no"] == clause_no:
            return len(clause["checkpoints"])
    return None


def list_versions(db: Session, org_id: uuid.UUID, module: str) -> list[TemplateVersion]:
    stmt = (select(TemplateVersion)
            .where(TemplateVersion.org_id == org_id, TemplateVersion.module == module)
            .order_by(TemplateVersion.version))
    return list(db.scalars(stmt).all())


def ensure_builtin(db: Session, org_id: uuid.UUID, module: str) -> TemplateVersion:
    """Make sure the organization has at least version 1 (the built-in checklist)."""
    versions = list_versions(db, org_id, module)
    if versions:
        return versions[-1]
    content = builtin_content(module)
    tv = TemplateVersion(org_id=org_id, module=module, version=1, checksum=checksum(content),
                         content=content, source_name="built-in")
    db.add(tv)
    db.flush()
    return tv


def latest_template(db: Session, org_id: uuid.UUID, module: str) -> TemplateVersion:
    return ensure_builtin(db, org_id, module)


def add_version(db: Session, org_id: uuid.UUID, module: str, content: dict,
                source_name: str | None, created_by: uuid.UUID | None) -> TemplateVersion:
    next_version = (db.scalar(select(func.max(TemplateVersion.version)).where(
        TemplateVersion.org_id == org_id, TemplateVersion.module == module)) or 0) + 1
    tv = TemplateVersion(org_id=org_id, module=module, version=next_version,
                         checksum=checksum(content), content=content,
                         source_name=source_name, created_by=created_by)
    db.add(tv)
    db.flush()
    return tv


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def diff_templates(old: dict, new: dict) -> dict:
    """Short human-readable summary of how a new checklist differs from an old one."""
    old_by_no = {c["no"]: c for c in old["clauses"]}
    new_by_no = {c["no"]: c for c in new["clauses"]}
    added = [c["name"] for no, c in new_by_no.items() if no not in old_by_no]
    removed = [c["name"] for no, c in old_by_no.items() if no not in new_by_no]
    renamed, changed_checkpoints, count_changes = [], 0, []
    for no, n in new_by_no.items():
        o = old_by_no.get(no)
        if o is None:
            continue
        if _norm(o["name"]) != _norm(n["name"]):
            renamed.append(f'{o["name"]} -> {n["name"]}')
        if len(o["checkpoints"]) != len(n["checkpoints"]):
            count_changes.append(
                f'{n["name"]}: {len(o["checkpoints"])} -> {len(n["checkpoints"])} checkpoints')
        else:
            changed_checkpoints += sum(
                1 for a, b in zip(o["checkpoints"], n["checkpoints"])
                if _norm(a["text"]) != _norm(b["text"]))
    return {
        "added_clauses": added,
        "removed_clauses": removed,
        "renamed_clauses": renamed,
        "checkpoint_count_changes": count_changes,
        "changed_checkpoint_texts": changed_checkpoints,
    }