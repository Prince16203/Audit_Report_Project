from functools import lru_cache

import yaml

from app.services.scoring import MODULES_DIR


@lru_cache
def load_template(module: str) -> dict:
    path = MODULES_DIR / module / "template.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def checkpoint_count(module: str, clause_no: int) -> int | None:
    """Number of checkpoints in a clause, or None if the clause does not exist."""
    for clause in load_template(module)["clauses"]:
        if clause["no"] == clause_no:
            return len(clause["checkpoints"])
    return None