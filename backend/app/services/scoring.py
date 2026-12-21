from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

import yaml

MODULES_DIR = Path(__file__).resolve().parent.parent / "modules"


class Status(str, Enum):
    FULL = "FULL"
    PARTIAL = "PARTIAL"
    NOT_COMPLIED = "NOT_COMPLIED"
    NA = "NA"


@dataclass(frozen=True)
class ScoringConfig:
    module: str
    max_per_checkpoint: int
    points: dict[Status, int]
    bands: list[dict]


@dataclass(frozen=True)
class ClauseScore:
    score: int
    max_score: int
    pct: float | None  # None when every checkpoint is NA


@dataclass
class AuditScore:
    clauses: dict[str, ClauseScore]
    total_score: int
    total_max: int
    pct: float | None
    counts: Counter = field(default_factory=Counter)


def load_config(module: str) -> ScoringConfig:
    path = MODULES_DIR / module / "scoring.yaml"
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return ScoringConfig(
        module=raw["module"],
        max_per_checkpoint=raw["max_per_checkpoint"],
        points={Status(k): v for k, v in raw["points"].items()},
        bands=raw["bands"],
    )


def score_clause(statuses: list[Status], cfg: ScoringConfig) -> ClauseScore:
    applicable = [s for s in statuses if s is not Status.NA]
    max_score = len(applicable) * cfg.max_per_checkpoint
    score = sum(cfg.points[s] for s in applicable)
    pct = (100 * score / max_score) if max_score else None
    return ClauseScore(score, max_score, pct)


def score_audit(clauses: dict[str, list[Status]], cfg: ScoringConfig) -> AuditScore:
    results = {name: score_clause(sts, cfg) for name, sts in clauses.items()}
    total_score = sum(r.score for r in results.values())
    total_max = sum(r.max_score for r in results.values())
    counts = Counter(s for sts in clauses.values() for s in sts)
    pct = (100 * total_score / total_max) if total_max else None
    return AuditScore(results, total_score, total_max, pct, counts)


def band_for(pct: float | None, cfg: ScoringConfig) -> dict | None:
    if pct is None:
        return None
    for band in cfg.bands:
        if pct >= band["min_pct"]:
            return band
    return cfg.bands[-1]