from pathlib import Path

import pytest
import yaml

from app.models import Audit
from app.services.templates import load_template

FIX = Path(__file__).parent / "fixtures"


def create_audit(client, headers, module="env"):
    r = client.post("/audits", json={"module": module, "title": "Q3 audit"}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["id"]


def save(client, headers, audit_id, clause, cp, status, **extra):
    body = {"clause_no": clause, "checkpoint_no": cp, "status": status, **extra}
    return client.put(f"/audits/{audit_id}/responses", json=body, headers=headers)


def test_create_audit_and_empty_checklist(client, world):
    audit_id = create_audit(client, world["auditor"])
    r = client.get(f"/audits/{audit_id}", headers=world["auditor"])
    assert r.status_code == 200
    assert r.json()["audit"]["template_version"] == 1
    clauses = r.json()["clauses"]
    assert len(clauses) == 40
    assert sum(len(c["checkpoints"]) for c in clauses) == 200
    assert all(cp["status"] is None for c in clauses for cp in c["checkpoints"])


def test_save_response_and_live_score(client, world):
    audit_id = create_audit(client, world["auditor"])
    r = save(client, world["auditor"], audit_id, 1, 1, "FULL", finding="Register in place")
    assert r.status_code == 200
    assert r.json()["finding"] == "Register in place"
    s = client.get(f"/audits/{audit_id}/score", headers=world["auditor"]).json()
    assert (s["total_score"], s["total_max"]) == (10, 10)
    assert s["pct"] == 100
    assert s["answered"] == 1 and s["unanswered"] == 199


def test_saving_again_overwrites(client, world):
    audit_id = create_audit(client, world["auditor"])
    save(client, world["auditor"], audit_id, 1, 1, "FULL")
    save(client, world["auditor"], audit_id, 1, 1, "PARTIAL")
    s = client.get(f"/audits/{audit_id}/score", headers=world["auditor"]).json()
    assert (s["total_score"], s["total_max"]) == (5, 10)
    assert s["counts"]["PARTIAL"] == 1 and s["counts"]["FULL"] == 0


def test_viewer_can_read_but_not_write(client, world):
    audit_id = create_audit(client, world["auditor"])
    assert client.get(f"/audits/{audit_id}", headers=world["viewer"]).status_code == 200
    assert save(client, world["viewer"], audit_id, 1, 1, "FULL").status_code == 403
    r = client.post("/audits", json={"module": "env", "title": "Nope nope"}, headers=world["viewer"])
    assert r.status_code == 403


def test_other_organization_cannot_see_audit(client, world):
    audit_id = create_audit(client, world["auditor"])
    assert client.get(f"/audits/{audit_id}", headers=world["outsider"]).status_code == 404
    assert client.get(f"/audits/{audit_id}/score", headers=world["outsider"]).status_code == 404
    assert client.get("/audits", headers=world["outsider"]).json() == []


def test_unknown_clause_or_checkpoint_rejected(client, world):
    audit_id = create_audit(client, world["auditor"])
    assert save(client, world["auditor"], audit_id, 99, 1, "FULL").status_code == 404
    assert save(client, world["auditor"], audit_id, 1, 6, "FULL").status_code == 404
    assert save(client, world["auditor"], audit_id, 1, 1, "MAYBE").status_code == 422


def test_final_audit_is_locked(client, world, db):
    audit_id = create_audit(client, world["auditor"])
    db.get(Audit, audit_id).status = "final"
    db.flush()
    assert save(client, world["auditor"], audit_id, 1, 1, "FULL").status_code == 409


def test_unknown_dev_user_gets_401(client, world):
    r = client.get("/audits", headers={"X-Dev-User": "nobody@test.local"})
    assert r.status_code == 401


@pytest.mark.parametrize("module,score,max_,pct", [("env", 1350, 1640, 82.3), ("hs", 2260, 2640, 85.6)])
def test_full_baseline_through_the_api(client, world, module, score, max_, pct):
    """Fill every checkpoint through the API and compare with the audit report totals."""
    baseline = yaml.safe_load((FIX / f"{module}_baseline.yaml").read_text(encoding="utf-8"))["clauses"]
    audit_id = create_audit(client, world["auditor"], module)
    for clause in load_template(module)["clauses"]:
        for i, status in enumerate(baseline[clause["name"]], start=1):
            assert save(client, world["auditor"], audit_id, clause["no"], i, status).status_code == 200
    s = client.get(f"/audits/{audit_id}/score", headers=world["auditor"]).json()
    assert (s["total_score"], s["total_max"]) == (score, max_)
    assert round(s["pct"], 1) == pct
    assert s["unanswered"] == 0
    assert len(s["clauses"]) == len(load_template(module)["clauses"])

def test_me_returns_roles(client, world):
    r = client.get("/me", headers=world["viewer"])
    assert r.status_code == 200
    assert r.json()["roles"] == {"env": "viewer", "hs": "viewer"}   