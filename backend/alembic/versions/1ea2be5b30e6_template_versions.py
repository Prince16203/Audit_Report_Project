"""template versions

Revision ID: 1ea2be5b30e6
Revises: 258c8e08f81e
Create Date: 2026-12-24 22:16:09.387647

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
import hashlib
import json
import uuid
from pathlib import Path

import yaml
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = '1ea2be5b30e6'
down_revision: Union[str, Sequence[str], None] = '258c8e08f81e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


BACKEND_DIR = Path(__file__).resolve().parents[2]


def _builtin_content(module: str) -> dict:
    path = BACKEND_DIR / "app" / "modules" / module / "template.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return {"clauses": raw["clauses"]}


def _checksum(content: dict) -> str:
    canonical = json.dumps(content, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def upgrade() -> None:
    op.create_table(
        "template_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("module", sa.String(length=8), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(length=64), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source_name", sa.String(length=300), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("module IN ('env','hs')", name="ck_template_module"),
        sa.ForeignKeyConstraint(["created_by"], ["core.users.id"]),
        sa.ForeignKeyConstraint(["org_id"], ["core.organizations.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("org_id", "module", "checksum", name="uq_template_org_module_checksum"),
        sa.UniqueConstraint("org_id", "module", "version", name="uq_template_org_module_version"),
        schema="core",
    )

    # Existing audits get their organization's version 1 (the built-in checklist).
    op.add_column("audits", sa.Column("template_version_id", sa.Uuid(), nullable=True), schema="core")
    bind = op.get_bind()
    pairs = bind.execute(sa.text("SELECT DISTINCT org_id, module FROM core.audits")).all()
    for org_id, module in pairs:
        content = _builtin_content(module)
        template_id = uuid.uuid4()
        bind.execute(
            sa.text(
                "INSERT INTO core.template_versions "
                "(id, org_id, module, version, checksum, content, source_name) "
                "VALUES (:id, :org_id, :module, 1, :checksum, CAST(:content AS jsonb), 'built-in')"
            ),
            {
                "id": template_id,
                "org_id": org_id,
                "module": module,
                "checksum": _checksum(content),
                "content": json.dumps(content, ensure_ascii=False),
            },
        )
        bind.execute(
            sa.text(
                "UPDATE core.audits SET template_version_id = :tv "
                "WHERE org_id = :org_id AND module = :module"
            ),
            {"tv": template_id, "org_id": org_id, "module": module},
        )

    op.alter_column("audits", "template_version_id", nullable=False, schema="core")
    op.create_foreign_key(
        "audits_template_version_id_fkey", "audits", "template_versions",
        ["template_version_id"], ["id"], source_schema="core", referent_schema="core",
    )


def downgrade() -> None:
    op.drop_constraint("audits_template_version_id_fkey", "audits", schema="core", type_="foreignkey")
    op.drop_column("audits", "template_version_id", schema="core")
    op.drop_table("template_versions", schema="core")
