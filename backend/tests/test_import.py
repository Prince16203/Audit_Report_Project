from io import BytesIO
from pathlib import Path

import yaml
from openpyxl import Workbook

from app.services.templates import load_template

FIX_DIR = Path(__file__).parent / "fixtures"

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
LABEL = {"FULL": "Fully Complied (10)", "PARTIAL": "Partially Complied (5)",
         "NOT_COMPLIED": "Not Complied (0)", "NA": "Not Applicable"}
HEADER = ["S. No.", "Clause / Area \nCOC Manual", "Ref. Clause No of COC", "Check Points",
          "Documents verified / evidenced\nOnsite Physical verification",
          "Compliance Status / Findings / Observation",
          "Compliance Status\n(Fully Complied (10) / Partly Complied (5) / Not Complied (0) / Not Applicable",
          "Score"]


def make_xlsx(module="env", statuses=None, new_text=None, blank=None):
    """Build a workbook shaped like the real audit sheets from the built-in template."""
    baseline = yaml.safe_load((FIX_DIR / f"{module}_baseline.yaml").read_text(encoding="utf-8"))["clauses"]
    wb = Workbook()
    ws = wb.active
    ws.title = "EMS-Audit Status" if module == "env" else "H&S-Audit Status"
    wb.create_sheet("Summary").append(["not the checklist"])
    ws.append(HEADER)
    for clause in load_template(module)["clauses"]:
        for i, cp in enumerate(clause["checkpoints"], start=1):
            key = (clause["no"], i)
            status = (statuses or {}).get(key, baseline[clause["name"]][i - 1])
            text = (new_text or {}).get(key, cp["text"])
            first = i == 1
            ws.append([
                clause["no"] if first else None,
                clause["name"] if first else None,
                clause["ref"] if first else None,
                text,
                "Doc",
                f"Finding {clause['no']}.{i}",
                "" if key == blank else LABEL.get(status, status),
                None,
            ])
    ws.append([])
    ws.append(["Total", None, None, None])
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def post(client, path, headers, data, content, name="audit.xlsx"):
    return client.post(path, data=data, files={"file": (name, content, XLSX)}, headers=headers)


def preview(client, headers, content, module="env"):
    return post(client, "/imports/excel/preview", headers, {"module": module}, content)


def do_import(client, headers, content, module="env", **extra):
    data = {"module": module, "title": "Imported audit", "period_label": "Q3", **extra}
    return post(client, "/imports/excel", headers, data, content)


def test_preview_of_matching_workbook(client, world):
    r = preview(client, world["auditor"], make_xlsx())
    assert r.status_code == 200, r.text
    p = r.json()
    assert (p["clauses"], p["checkpoints"], p["answered"], p["unanswered"]) == (40, 200, 200, 0)
    assert (p["total_score"], p["total_max"]) == (1350, 1640)
    assert round(p["pct"], 1) == 82.3
    assert p["matches_version"] == 1 and p["requires_new_version"] is False
    assert p["errors"] == [] and p["can_import"] is True
    assert p["sheet"] == "EMS-Audit Status"


def test_import_keeps_statuses_findings_and_documents(client, world):
    r = do_import(client, world["auditor"], make_xlsx())
    assert r.status_code == 201, r.text
    audit = r.json()
    assert audit["template_version"] == 1 and audit["title"] == "Imported audit"
    score = client.get(f"/audits/{audit['id']}/score", headers=world["auditor"]).json()
    assert (score["total_score"], score["total_max"], score["unanswered"]) == (1350, 1640, 0)
    cp = client.get(f"/audits/{audit['id']}", headers=world["auditor"]).json()["clauses"][0]["checkpoints"][0]
    assert cp["finding"] == "Finding 1.1" and cp["documents"] == "Doc"


def test_health_and_safety_workbook_also_works(client, world):
    p = preview(client, world["auditor"], make_xlsx("hs"), module="hs").json()
    assert (p["clauses"], p["checkpoints"]) == (61, 305)
    assert (p["total_score"], p["total_max"]) == (2260, 2640)
    assert p["matches_version"] == 1


def test_blank_status_is_left_unanswered(client, world):
    content = make_xlsx(blank=(1, 1))
    p = preview(client, world["auditor"], content).json()
    assert p["answered"] == 199 and p["unanswered"] == 1
    assert any("no status" in w for w in p["warnings"])
    audit = do_import(client, world["auditor"], content).json()
    score = client.get(f"/audits/{audit['id']}/score", headers=world["auditor"]).json()
    assert score["unanswered"] == 1


def test_unknown_status_blocks_import(client, world):
    content = make_xlsx(statuses={(2, 3): "Mostly done"})
    p = preview(client, world["auditor"], content).json()
    assert p["can_import"] is False
    assert any("unknown status" in e for e in p["errors"])
    r = do_import(client, world["auditor"], content)
    assert r.status_code == 422


def test_changed_checklist_needs_an_admin_to_create_a_version(client, world):
    first = do_import(client, world["auditor"], make_xlsx()).json()  # an audit on version 1
    changed = make_xlsx(new_text={(1, 1): "1. A reworded question?"})

    p = preview(client, world["auditor"], changed).json()
    assert p["requires_new_version"] is True and p["matches_version"] is None
    assert p["diff"]["changed_checkpoint_texts"] == 1

    assert do_import(client, world["admin"], changed).status_code == 409
    r = do_import(client, world["auditor"], changed, create_new_template="true")
    assert r.status_code == 403

    r = do_import(client, world["admin"], changed, create_new_template="true")
    assert r.status_code == 201, r.text
    assert r.json()["template_version"] == 2

    # The old audit still shows its original question; the new one shows the new text.
    old = client.get(f"/audits/{first['id']}", headers=world["auditor"]).json()
    new = client.get(f"/audits/{r.json()['id']}", headers=world["auditor"]).json()
    assert old["clauses"][0]["checkpoints"][0]["text"] != "1. A reworded question?"
    assert new["clauses"][0]["checkpoints"][0]["text"] == "1. A reworded question?"

    # Uploading the same changed file again reuses version 2.
    again = do_import(client, world["auditor"], changed)
    assert again.status_code == 201 and again.json()["template_version"] == 2


def test_new_audits_use_the_latest_version(client, world):
    changed = make_xlsx(new_text={(1, 1): "1. A reworded question?"})
    do_import(client, world["admin"], changed, create_new_template="true")
    r = client.post("/audits", json={"module": "env", "title": "Blank audit"}, headers=world["auditor"])
    assert r.json()["template_version"] == 2


def test_templates_are_separate_per_organization(client, world):
    changed = make_xlsx(new_text={(1, 1): "1. A reworded question?"})
    do_import(client, world["admin"], changed, create_new_template="true")
    r = client.post("/audits", json={"module": "env", "title": "Other org audit"}, headers=world["outsider"])
    assert r.json()["template_version"] == 1


def test_viewer_cannot_import(client, world):
    assert preview(client, world["viewer"], make_xlsx()).status_code == 403
    assert do_import(client, world["viewer"], make_xlsx()).status_code == 403


def test_rejects_wrong_files(client, world):
    r = post(client, "/imports/excel/preview", world["auditor"], {"module": "env"}, b"a,b", name="data.csv")
    assert r.status_code == 400
    p = preview(client, world["auditor"], b"this is not a zip file").json()
    assert p["can_import"] is False and any("not a valid" in e for e in p["errors"])