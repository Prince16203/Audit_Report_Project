import pytest

from app.services.scoring import Status as S, band_for, load_config, score_audit, score_clause

F, P, N, NA = S.FULL, S.PARTIAL, S.NOT_COMPLIED, S.NA
cfg = load_config("env")


def test_legal_requirements_90_percent():
    r = score_clause([F, F, P, F, F], cfg)
    assert (r.score, r.max_score) == (45, 50)
    assert r.pct == pytest.approx(90)


def test_water_pollution_excludes_na_from_max():
    r = score_clause([P, NA, NA, P, P], cfg)
    assert (r.score, r.max_score) == (15, 30)
    assert r.pct == pytest.approx(50)


def test_incident_reporting_with_not_complied():
    r = score_clause([F, N, NA, NA, NA], cfg)
    assert (r.score, r.max_score) == (10, 20)


def test_communication_rounds_to_88_in_report():
    r = score_clause([F, F, NA, P, F], cfg)
    assert (r.score, r.max_score) == (35, 40)
    assert round(r.pct) == 88


def test_all_na_clause_has_no_percentage():
    r = score_clause([NA] * 5, cfg)
    assert r.max_score == 0 and r.pct is None


def test_audit_totals_and_counts():
    a = score_audit(
        {
            "Legal": [F, F, P, F, F],
            "Water": [P, NA, NA, P, P],
        },
        cfg,
    )
    assert (a.total_score, a.total_max) == (60, 80)
    assert a.pct == pytest.approx(75)
    assert a.counts[S.FULL] == 4 and a.counts[S.NA] == 2


def test_bands():
    assert band_for(95, cfg)["label"] == "90-100%"
    assert band_for(75, cfg)["label"] == "75-90%"
    assert band_for(50, cfg)["label"] == "below 60%"
    assert band_for(None, cfg) is None


def test_noise_clause_differs_from_report():
    # Report sheet shows 20/30 (67%) and the PDF shows NA for this clause.
    # By the rules, two applicable checkpoints give 20/20 = 100%.
    r = score_clause([NA, F, NA, NA, F], cfg)
    assert (r.score, r.max_score) == (20, 20)