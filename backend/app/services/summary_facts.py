"""Turn an audit into the plain facts the AI writes from, and check its text against them.

All numbers come from the scoring engine. The AI only words them.
"""
import hashlib
import json
import re

from app.services.scoring import ScoringConfig, Status, band_for, score_audit

MAX_GAPS = 60
CHECKPOINT_CHARS = 200
FINDING_CHARS = 400


def _cut(text: str | None, limit: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_facts(audit, answers: dict, cfg: ScoringConfig, module_name: str) -> dict:
    clauses = audit.template.content["clauses"]
    statuses: dict[str, list[Status]] = {str(c["no"]): [] for c in clauses}
    unanswered = 0
    gaps: list[dict] = []
    for c in clauses:
        for i, cp in enumerate(c["checkpoints"], start=1):
            r = answers.get((c["no"], i))
            if r is None:
                unanswered += 1
                continue
            statuses[str(c["no"])].append(Status(r.status))
            if r.status in ("PARTIAL", "NOT_COMPLIED"):
                gaps.append({
                    "clause_no": c["no"],
                    "clause": c["name"],
                    "checkpoint": _cut(cp["text"], CHECKPOINT_CHARS),
                    "status": r.status,
                    "finding": _cut(r.finding, FINDING_CHARS),
                })

    result = score_audit(statuses, cfg)
    band = band_for(result.pct, cfg)

    clause_rows = []
    for c in clauses:
        cs = result.clauses[str(c["no"])]
        clause_rows.append({
            "no": c["no"], "name": c["name"],
            "pct": None if cs.pct is None else round(cs.pct, 1),
            "score": cs.score, "max": cs.max_score,
        })

    scored = [r for r in clause_rows if r["pct"] is not None]
    gaps.sort(key=lambda g: g["status"] != "NOT_COMPLIED")  # stable: not complied first
    return {
        "module": module_name,
        "audit": {"title": audit.title, "period": audit.period_label},
        "overall": {
            "pct": None if result.pct is None else round(result.pct, 1),
            "score": result.total_score,
            "max": result.total_max,
            "band": band["label"] if band else None,
        },
        "counts": {s.value: result.counts.get(s, 0) for s in Status},
        "answered": sum(len(v) for v in statuses.values()),
        "unanswered": unanswered,
        "derived": {
            "clauses_scored": len(scored),
            "clauses_at_100": sum(1 for r in scored if r["pct"] == 100),
            "clauses_below_75": sum(1 for r in scored if r["pct"] < 75),
            "clauses_below_60": sum(1 for r in scored if r["pct"] < 60),
        },
        "clauses": clause_rows,
        "strengths": [r["name"] for r in scored if r["pct"] == 100],
        "gaps_total": len(gaps),
        "gaps_shown": min(len(gaps), MAX_GAPS),
        "gaps": gaps[:MAX_GAPS],
    }


def facts_checksum(facts: dict) -> str:
    """Fingerprint of the audit data (not the title), used to notice when a draft is out of date."""
    body = {k: v for k, v in facts.items() if k != "audit"}
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _tokens(text: str) -> list[str]:
    return _NUMBER.findall(re.sub(r"(?<=\d),(?=\d{3})", "", text))


def _allowed_numbers(value, out: set[str]) -> None:
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        out.add(str(int(value)) if float(value).is_integer() else str(value))
        out.add(str(round(value)))
        out.add(f"{value:.1f}")
    elif isinstance(value, str):
        out.update(_tokens(value))
    elif isinstance(value, dict):
        for v in value.values():
            _allowed_numbers(v, out)
    elif isinstance(value, list):
        for v in value:
            _allowed_numbers(v, out)


def number_warnings(content: dict, facts: dict) -> list[str]:
    """Figures in the summary text that do not appear anywhere in the audit data."""
    parts = [content["overview"], content["conclusion"]]
    for p in content["positives"]:
        parts += [p["title"], p["detail"]]
    for i in content["improvements"]:
        parts += [i["area"], i["detail"]]

    allowed: set[str] = set()
    _allowed_numbers(facts, allowed)
    seen: list[str] = []
    for token in _tokens(" ".join(parts)):
        integer_part = token.split(".")[0]
        if token in allowed or len(integer_part) >= 4 or token in seen:
            continue  # 4+ digits are years or standard numbers such as ISO 14001
        seen.append(token)
    return [f"The figure {t} does not appear in the audit data. Check it." for t in seen[:10]]