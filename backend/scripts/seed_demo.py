"""Create a demo organization, two users and (optionally) a pre-filled Environment audit.

Run from backend/ with the venv active and Postgres up:
    python -m scripts.seed_demo
    python -m scripts.seed_demo --with-baseline
"""
import argparse
from pathlib import Path

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal
from app.models import Audit, EnvResponse, Membership, Organization, User
from app.services.templates import latest_template

FIXTURE = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "env_baseline.yaml"
DEMO_ORG = "Demo Organization"
BASELINE_TITLE = "Demo: BH-03 Environment (July to Sep 2026 baseline)"

USERS = [
    ("auditor@demo.local", "Demo Auditor", "auditor"),
    ("viewer@demo.local", "Demo Viewer", "viewer"),
]


def get_or_create_org(db: Session) -> Organization:
    org = db.scalar(select(Organization).where(Organization.name == DEMO_ORG))
    if org is None:
        org = Organization(name=DEMO_ORG)
        db.add(org)
        db.flush()
    return org


def get_or_create_user(db: Session, org: Organization, email: str, name: str, role: str) -> User:
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(org_id=org.id, auth_sub=f"dev|{email}", email=email, full_name=name)
        db.add(user)
        db.flush()
    for module in ("env", "hs"):
        exists = db.scalar(select(Membership).where(
            Membership.user_id == user.id, Membership.module == module))
        if exists is None:
            db.add(Membership(org_id=org.id, user_id=user.id, module=module, role=role))
    return user


def seed_baseline(db: Session, org: Organization, creator: User) -> None:
    audit = db.scalar(select(Audit).where(Audit.org_id == org.id, Audit.title == BASELINE_TITLE))
    if audit is not None:
        print("baseline audit already exists, skipping")
        return
    baseline = yaml.safe_load(FIXTURE.read_text(encoding="utf-8"))["clauses"]
    template = latest_template(db, org.id, "env")
    audit = Audit(org_id=org.id, module="env", title=BASELINE_TITLE,
                  period_label="July to Sep 2026", template_version_id=template.id,
                  created_by=creator.id)
    db.add(audit)
    db.flush()
    rows = []
    for clause in template.content["clauses"]:
        statuses = baseline[clause["name"]]
        assert len(statuses) == len(clause["checkpoints"]), clause["name"]
        for i, status in enumerate(statuses, start=1):
            rows.append(EnvResponse(org_id=org.id, audit_id=audit.id, clause_no=clause["no"],
                                    checkpoint_no=i, status=status))
    db.add_all(rows)
    print(f"baseline audit created with {len(rows)} responses")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--with-baseline", action="store_true")
    args = parser.parse_args()
    with SessionLocal() as db:
        org = get_or_create_org(db)
        users = [get_or_create_user(db, org, *u) for u in USERS]
        if args.with_baseline:
            seed_baseline(db, org, users[0])
        db.commit()
    print("seeded: " + ", ".join(u[0] for u in USERS))


if __name__ == "__main__":
    main()