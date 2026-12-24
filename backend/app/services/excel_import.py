"""Read an audit workbook (.xlsx) into a checklist (clauses and checkpoints) plus answers.

Expected sheet: one header row, then one row per checkpoint. The clause name and
reference are filled only on the first row of each clause. Columns are found by header
text (S. No., Clause, Ref., Check Points, Documents, Findings/Observation, Compliance Status).
"""
import re
import zipfile
from dataclasses import dataclass, field
from io import BytesIO

from openpyxl import load_workbook

from app.services.scoring import Status

MAX_ROWS = 5000
FINDING_MAX = 5000
DOCUMENTS_MAX = 2000

STATUS_MAP = {
    "fully complied": Status.FULL,
    "partially complied": Status.PARTIAL,
    "partly complied": Status.PARTIAL,
    "not complied": Status.NOT_COMPLIED,
    "not applicable": Status.NA,
}


@dataclass
class ParsedAnswer:
    clause_no: int
    checkpoint_no: int
    status: Status
    finding: str | None
    documents: str | None


@dataclass
class ParsedWorkbook:
    sheet: str | None = None
    content: dict = field(default_factory=lambda: {"clauses": []})
    answers: list[ParsedAnswer] = field(default_factory=list)
    unanswered: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _clean(value) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def _status(raw: str) -> Status | None:
    key = re.sub(r"\s*\(.*?\)\s*", "", raw).strip().lower()
    return STATUS_MAP.get(key)


def _map_columns(row: tuple) -> dict[str, int] | None:
    """Match header cells to column roles. Returns None if this is not the header row."""
    cols: dict[str, int] = {}
    for i, cell in enumerate(row):
        h = _clean(cell).lower()
        if not h:
            continue
        if "s. no" in h or h in ("s.no", "s no", "sr no", "sr. no."):
            cols.setdefault("no", i)
        elif "ref" in h and "clause" in h:
            cols.setdefault("ref", i)
        elif "check point" in h or "checkpoint" in h:
            cols.setdefault("checkpoint", i)
        elif "document" in h:
            cols.setdefault("documents", i)
        elif "finding" in h or "observation" in h:
            cols.setdefault("finding", i)
        elif "compliance status" in h:
            cols.setdefault("status", i)
        elif "clause" in h or "area" in h:
            cols.setdefault("clause", i)
    if {"clause", "checkpoint", "status"} <= cols.keys():
        return cols
    return None


def parse_workbook(data: bytes, sheet: str | None = None) -> ParsedWorkbook:
    out = ParsedWorkbook()
    try:
        wb = load_workbook(BytesIO(data), read_only=True, data_only=True)
    except (zipfile.BadZipFile, KeyError, ValueError, OSError):
        out.errors.append("This is not a valid .xlsx file.")
        return out
    except Exception:
        out.errors.append("The workbook could not be read. Save it as .xlsx and try again.")
        return out

    names = wb.sheetnames
    if sheet:
        if sheet not in names:
            out.errors.append(f"Sheet '{sheet}' not found. Sheets in the file: {', '.join(names)}.")
            return out
        chosen = sheet
    else:
        candidates = [n for n in names if "audit status" in n.lower()]
        if len(candidates) == 1:
            chosen = candidates[0]
        elif len(names) == 1:
            chosen = names[0]
        else:
            out.errors.append(
                "Could not tell which sheet holds the checklist. "
                f"Sheets in the file: {', '.join(names)}. Choose one."
            )
            return out
    out.sheet = chosen

    rows = []
    for idx, row in enumerate(wb[chosen].iter_rows(values_only=True), start=1):
        if idx > MAX_ROWS:
            out.errors.append(f"The sheet has more than {MAX_ROWS} rows.")
            return out
        rows.append(row)

    header_idx, cols = None, None
    for i, row in enumerate(rows[:10]):
        found = _map_columns(row)
        if found:
            header_idx, cols = i, found
            break
    if cols is None or header_idx is None:
        out.errors.append(
            "Could not find the header row. Expected columns like 'Clause / Area', "
            "'Check Points' and 'Compliance Status'."
        )
        return out
    for optional in ("ref", "documents", "finding"):
        if optional not in cols:
            out.warnings.append(f"No '{optional}' column found; that information will be empty.")

    def cell(row: tuple, role: str) -> str:
        i = cols.get(role) if cols else None
        return _clean(row[i]) if i is not None and i < len(row) else ""

    clauses: list[dict] = []
    seen_nos: set[int] = set()
    truncated = 0
    for offset, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        checkpoint = cell(row, "checkpoint")
        if not checkpoint:
            continue  # blank or footer row such as "Total"
        clause_name = cell(row, "clause")
        if clause_name:
            raw_no = cell(row, "no")
            no = int(raw_no) if raw_no.isdigit() else len(clauses) + 1
            if no in seen_nos:
                out.errors.append(f"Row {offset}: clause number {no} appears twice.")
            seen_nos.add(no)
            clauses.append({"no": no, "name": clause_name, "ref": cell(row, "ref"), "checkpoints": []})
        if not clauses:
            out.errors.append(f"Row {offset}: checkpoint found before any clause name.")
            continue

        clause = clauses[-1]
        clause["checkpoints"].append({"text": checkpoint})
        cp_no = len(clause["checkpoints"])

        raw_status = cell(row, "status")
        if not raw_status:
            out.unanswered += 1
            continue
        status = _status(raw_status)
        if status is None:
            out.errors.append(
                f"Row {offset}: unknown status '{raw_status}'. Use Fully Complied, "
                "Partially Complied, Not Complied or Not Applicable."
            )
            continue

        finding = cell(row, "finding")
        documents = cell(row, "documents")
        if len(finding) > FINDING_MAX:
            finding, truncated = finding[:FINDING_MAX], truncated + 1
        if len(documents) > DOCUMENTS_MAX:
            documents, truncated = documents[:DOCUMENTS_MAX], truncated + 1
        out.answers.append(ParsedAnswer(clause["no"], cp_no, status, finding or None, documents or None))

    if not clauses:
        out.errors.append("No checkpoints found below the header row.")
    if truncated:
        out.warnings.append(f"{truncated} long text value(s) were shortened.")
    if out.unanswered:
        out.warnings.append(
            f"{out.unanswered} checkpoint(s) have no status and will be left unanswered."
        )
    out.content = {"clauses": clauses}
    return out