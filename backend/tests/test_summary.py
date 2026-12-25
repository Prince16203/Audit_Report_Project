from types import SimpleNamespace

import pytest

from app.api.summaries import get_generator
from app.core.config import settings
from app.main import app
from app.schemas.summary import SummaryContent
from app.services.llm_summary import SummaryError, SummaryNotConfigured, generate_with_claude
from app.services.summary_facts import number_warnings

GOOD = {
    "overview": "The audit scored 82.3 percent overall, in the 75-90% band.",
    "positives": [{"title": "Policy", "detail": "Environmental Policy scored 100%."}],
    "improvements": [{"area": "Housekeeping", "detail": "Clause 24 needs work.", "priority": "high"}],
    "conclusion": "The project has a satisfactory foundation.",
}


class FakeGenerator:
    def __init__(self, content=None, error=None):
        self.content = content or GOOD
        self.error = error
        self.calls = []

    def __call__(self, facts, module_name):
        self.calls.append((facts, module_name))
        if self.error:
            raise self.error
        return self.content, "fake-model"


@pytest.fixture(autouse=True)
def no_wait(monkeypatch):
    monkeypatch.setattr(settings, "summary_min_interval_seconds", 0)


@pytest.fixture()
def fake(client):
    gen = FakeGenerator()
    app.dependency_overrides[get_generator] = lambda: gen
    return gen


def new_audit(client, headers, module="env"):
    r = client.post("/audits", json={"module": module, "title": "Summary audit"}, headers=headers)
    return r.json()["id"]


def answer(client, headers, audit_id, clause=1, cp=1, status="FULL", finding=None):
    body = {"clause_no": clause, "checkpoint_no": cp, "status": status, "finding": finding}
    assert client.put(f"/audits/{audit_id}/responses", json=body, headers=headers).status_code == 200


def url(audit_id, tail=""):
    return f"/audits/{audit_id}/summary{tail}"


def test_cannot_generate_with_no_answers(client, world, fake):
    a = new_audit(client, world["auditor"])
    assert client.post(url(a, "/generate"), headers=world["auditor"]).status_code == 422
    assert fake.calls == []


def test_generate_creates_a_draft(client, world, fake):
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a, finding="Register is out of date")
    assert client.get(url(a), headers=world["auditor"]).json() is None
    r = client.post(url(a, "/generate"), headers=world["auditor"])
    assert r.status_code == 200, r.text
    s = r.json()
    assert s["status"] == "draft" and s["edited"] is False and s["model"] == "fake-model"
    assert s["stale"] is False and s["content"]["overview"].startswith("The audit scored")
    facts, module_name = fake.calls[0]
    assert module_name == "Environment" and facts["answered"] == 1
    assert facts["overall"]["score"] == 10 and facts["overall"]["max"] == 10


def test_facts_list_the_gaps_with_findings(client, world, fake):
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a, 1, 1, "NOT_COMPLIED", "No legal register on site")
    answer(client, world["auditor"], a, 1, 2, "PARTIAL", "Register not updated")
    answer(client, world["auditor"], a, 1, 3, "FULL", "Fine")
    client.post(url(a, "/generate"), headers=world["auditor"])
    facts = fake.calls[0][0]
    assert facts["gaps_total"] == 2
    assert [g["status"] for g in facts["gaps"]] == ["NOT_COMPLIED", "PARTIAL"]
    assert facts["gaps"][0]["finding"] == "No legal register on site"
    assert facts["counts"]["FULL"] == 1


def test_unknown_figures_are_flagged(client, world, fake):
    fake.content = {**GOOD, "overview": "Compliance was 82.3% with 77 gaps."}
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a)
    s = client.post(url(a, "/generate"), headers=world["auditor"]).json()
    # This tiny audit scored 100%, so both 82.3 and 77 are figures the data does not contain.
    assert any("82.3" in w for w in s["number_warnings"])
    assert any("77" in w for w in s["number_warnings"])


def test_number_check_accepts_figures_from_the_data():
    facts = {"overall": {"pct": 82.3, "score": 1350, "max": 1640}, "counts": {"FULL": 112}, "clauses": []}
    ok = {"overview": "Scored 82.3% (1,350 of 1640) with 112 full items under ISO 14001 in 2026.",
          "positives": [], "improvements": [], "conclusion": "Done."}
    assert number_warnings(ok, facts) == []
    bad = {**ok, "conclusion": "Another 91% was reached."}
    assert len(number_warnings(bad, facts)) == 1


def test_edit_then_approve_flow(client, world, fake):
    h = world["auditor"]
    a = new_audit(client, h)
    answer(client, h, a)
    client.post(url(a, "/generate"), headers=h)

    edited = {**GOOD, "conclusion": "A person rewrote this conclusion."}
    r = client.put(url(a), json=edited, headers=h)
    assert r.status_code == 200 and r.json()["edited"] is True
    assert r.json()["content"]["conclusion"] == "A person rewrote this conclusion."

    r = client.post(url(a, "/approve"), json={}, headers=h)
    assert r.status_code == 200
    s = r.json()
    assert s["status"] == "approved" and s["approved_by"].startswith("auditor-")

    assert client.put(url(a), json=edited, headers=h).status_code == 409
    assert client.post(url(a, "/generate"), headers=h).status_code == 409
    assert client.post(url(a, "/approve"), json={}, headers=h).status_code == 409

    r = client.post(url(a, "/reopen"), headers=h)
    assert r.json()["status"] == "draft" and r.json()["approved_by"] is None
    assert client.put(url(a), json=edited, headers=h).status_code == 200


def test_stale_summary_needs_confirmation_to_approve(client, world, fake):
    h = world["auditor"]
    a = new_audit(client, h)
    answer(client, h, a, 1, 1, "FULL")
    client.post(url(a, "/generate"), headers=h)
    answer(client, h, a, 1, 2, "NOT_COMPLIED", "New problem")
    assert client.get(url(a), headers=h).json()["stale"] is True

    r = client.post(url(a, "/approve"), json={}, headers=h)
    assert r.status_code == 409 and "Scores changed" in r.json()["detail"]
    r = client.post(url(a, "/approve"), json={"confirm_stale": True}, headers=h)
    assert r.status_code == 200 and r.json()["status"] == "approved"


def test_regenerating_replaces_edits_and_clears_stale(client, world, fake):
    h = world["auditor"]
    a = new_audit(client, h)
    answer(client, h, a)
    client.post(url(a, "/generate"), headers=h)
    client.put(url(a), json={**GOOD, "conclusion": "Edited."}, headers=h)
    answer(client, h, a, 1, 2, "PARTIAL")
    s = client.post(url(a, "/generate"), headers=h).json()
    assert s["edited"] is False and s["stale"] is False
    assert s["content"]["conclusion"] == GOOD["conclusion"]


def test_viewers_only_see_approved_summaries(client, world, fake):
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a)
    client.post(url(a, "/generate"), headers=world["auditor"])
    assert client.get(url(a), headers=world["viewer"]).json() is None
    assert client.post(url(a, "/generate"), headers=world["viewer"]).status_code == 403
    assert client.put(url(a), json=GOOD, headers=world["viewer"]).status_code == 403
    assert client.post(url(a, "/approve"), json={}, headers=world["viewer"]).status_code == 403

    client.post(url(a, "/approve"), json={}, headers=world["auditor"])
    seen = client.get(url(a), headers=world["viewer"]).json()
    assert seen["status"] == "approved"


def test_other_organization_cannot_reach_the_summary(client, world, fake):
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a)
    client.post(url(a, "/generate"), headers=world["auditor"])
    assert client.get(url(a), headers=world["outsider"]).status_code == 404
    assert client.post(url(a, "/generate"), headers=world["outsider"]).status_code == 404


def test_ai_failures_become_clear_errors(client, world, fake):
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a)
    fake.error = SummaryError("The AI service could not be reached or returned an error. Try again.")
    assert client.post(url(a, "/generate"), headers=world["auditor"]).status_code == 502
    fake.error = SummaryNotConfigured("AI summaries are not set up: ANTHROPIC_API_KEY is missing.")
    r = client.post(url(a, "/generate"), headers=world["auditor"])
    assert r.status_code == 503 and "ANTHROPIC_API_KEY" in r.json()["detail"]
    assert client.get(url(a), headers=world["auditor"]).json() is None  # nothing was saved


def test_generation_rate_limit(client, world, fake, monkeypatch):
    monkeypatch.setattr(settings, "summary_min_interval_seconds", 60)
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a)
    assert client.post(url(a, "/generate"), headers=world["auditor"]).status_code == 200
    assert client.post(url(a, "/generate"), headers=world["auditor"]).status_code == 429


def test_invalid_edit_is_rejected(client, world, fake):
    a = new_audit(client, world["auditor"])
    answer(client, world["auditor"], a)
    client.post(url(a, "/generate"), headers=world["auditor"])
    bad = {**GOOD, "improvements": [{"area": "x", "detail": "y", "priority": "urgent"}]}
    assert client.put(url(a), json=bad, headers=world["auditor"]).status_code == 422


# --- the Claude client itself, with a fake SDK client -------------------------------------------

def fake_client(content=None, stop_reason="tool_use", raises=None):
    def create(**kwargs):
        create.kwargs = kwargs
        if raises:
            raise raises
        blocks = [] if content is None else [
            SimpleNamespace(type="tool_use", name="submit_summary", input=content)]
        return SimpleNamespace(content=blocks, stop_reason=stop_reason, model="claude-test")

    return SimpleNamespace(messages=SimpleNamespace(create=create))


def test_claude_client_returns_validated_content():
    c = fake_client(GOOD)
    content, model = generate_with_claude({"module": "Environment"}, "Environment", client=c)
    assert model == "claude-test" and SummaryContent.model_validate(content)
    sent = c.messages.create.kwargs
    assert sent["tool_choice"] == {"type": "tool", "name": "submit_summary"}
    assert "<audit_facts>" in sent["messages"][0]["content"]
    assert "untrusted" in sent["system"]


def test_claude_client_failure_modes():
    with pytest.raises(SummaryError):
        generate_with_claude({}, "Environment", client=fake_client(None))
    with pytest.raises(SummaryError):
        generate_with_claude({}, "Environment", client=fake_client({**GOOD, "overview": ""}))
    with pytest.raises(SummaryError):
        generate_with_claude({}, "Environment", client=fake_client(GOOD, stop_reason="max_tokens"))
    with pytest.raises(SummaryError):
        generate_with_claude({}, "Environment", client=fake_client(raises=RuntimeError("boom")))


def test_missing_api_key_is_reported(monkeypatch):
    monkeypatch.setattr(settings, "anthropic_api_key", None)
    with pytest.raises(SummaryNotConfigured):
        generate_with_claude({}, "Environment")