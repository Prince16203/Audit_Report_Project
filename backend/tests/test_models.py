from app.models import Base


def test_all_tables_registered():
    names = set(Base.metadata.tables)
    assert {"core.organizations", "core.users", "core.memberships", "core.audits",
            "core.activity_log", "env.responses", "env.evidence",
            "hs.responses", "hs.evidence"} <= names