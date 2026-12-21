"""Convert an audit checklist .xlsx into template.yaml and a baseline fixture."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import openpyxl
import yaml

ROOT = Path(__file__).resolve().parent.parent
STATUS_MAP = {
    "fully complied": "FULL",
    "partially complied": "PARTIAL",
    "not complied": "NOT_COMPLIED",
    "not applicable": "NA",
}


def to_status(raw):
    if raw is None:
        return None
    key = re.sub(r"\s*\(.*?\)\s*", "", str(raw)).strip().lower()
    if key not in STATUS_MAP:
        raise ValueError(f"Unknown status text: {raw!r}")
    return STATUS_MAP[key]


def clean(text) -> str:
    return re.sub(r"\s+", " ", str(text)).strip() if text is not None else ""


def read_sheet(xlsx: Path, sheet: str) -> list[dict]:
    ws = openpyxl.load_workbook(xlsx, data_only=True)[sheet]
    clauses: list[dict] = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        a, b, c, d, e, f, g = row[:7]
        if d is None:
            continue
        if b is not None:  # merged clause cells keep their value on the first row only
            clauses.append({"no": int(a), "name": clean(b), "ref": clean(c), "checkpoints": []})
        status = to_status(g)
        if status is None:
            continue
        clauses[-1]["checkpoints"].append({"text": clean(d), "status": status})
    return clauses


def main(module: str, xlsx: str, sheet: str) -> None:
    clauses = read_sheet(Path(xlsx), sheet)
    template = {
        "module": module,
        "clauses": [
            {"no": c["no"], "name": c["name"], "ref": c["ref"],
             "checkpoints": [{"text": cp["text"]} for cp in c["checkpoints"]]}
            for c in clauses
        ],
    }
    baseline = {
        "module": module,
        "clauses": {c["name"]: [cp["status"] for cp in c["checkpoints"]] for c in clauses},
    }
    out_tpl = ROOT / "app" / "modules" / module / "template.yaml"
    out_base = ROOT / "tests" / "fixtures" / f"{module}_baseline.yaml"
    out_base.parent.mkdir(parents=True, exist_ok=True)
    dump = dict(allow_unicode=True, sort_keys=False, width=100)
    out_tpl.write_text(yaml.safe_dump(template, **dump), encoding="utf-8")
    out_base.write_text(yaml.safe_dump(baseline, **dump), encoding="utf-8")
    n = sum(len(c["checkpoints"]) for c in clauses)
    print(f"{module}: {len(clauses)} clauses, {n} checkpoints")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: import_checklist.py <env|hs> <xlsx> <sheet name>")
    main(*sys.argv[1:])