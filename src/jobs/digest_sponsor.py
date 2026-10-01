"""Local sponsor check for the daily cloud-routine digest.

The cloud routine can't reach `data/sponsors.db` (no device bridge, and the
GOV.UK register CSV is blocked by its network policy), so its "Sponsor
Status" column is only ever a best guess. This module re-checks every row of
a downloaded `UK_Job_Digest_*.md` against the local register using the same
`check_sponsor_status` the rest of the app uses, and appends one column with
the result. Nothing is guessed: agency-looking names and unresolved matches
are labelled as such, and a register hit is a licence, not a promise to
sponsor this role (see `sponsor_check.LICENCE_CAVEAT`).
"""

from __future__ import annotations

import csv
import io
import re
import sqlite3
from dataclasses import dataclass

from jobs.sponsor_check import (
    CANNOT_VERIFY,
    CONFIRMED,
    FUZZY_MATCH,
    NOT_FOUND,
    SKIPPED,
    USER_CONFIRMED,
    USER_FLAGGED,
    check_sponsor_status,
)

NEW_COLUMN = "Local register check"

_LABELS = {
    CONFIRMED: "LICENSED",
    USER_CONFIRMED: "LICENSED (your notes)",
    FUZZY_MATCH: "SIMILAR NAME",
    NOT_FOUND: "NOT ON REGISTER",
    CANNOT_VERIFY: "CANNOT VERIFY",
    USER_FLAGGED: "FLAGGED (your notes)",
    SKIPPED: "SKIPPED",
}

# Disclosed heuristic, not a verdict: a recruiter's own licence says nothing
# about the hiring employer, so these rows get a warning next to the lookup.
_AGENCY_HINT = re.compile(r"recruit|staffing|talent|headhunt|\bsearch\b|\bselection\b", re.IGNORECASE)

FOOTER = (
    "\n_Local register check: LICENSED means the employer holds a sponsor licence in the local "
    "Home Office register snapshot, not that it will sponsor this role. SIMILAR NAME means no "
    "exact match - compare the registered name and town to the posting. AGENCY? means the "
    "company looks like a recruiter; check the real employer._\n"
)


@dataclass(frozen=True)
class RowCheck:
    company: str
    status: str
    cell: str


def _split_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _is_separator(cells: list[str]) -> bool:
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells)


_UNDISCLOSED = re.compile(r"undisclosed|not named|not stated|unknown employer", re.IGNORECASE)
_STATUS_RANK = {CONFIRMED: 0, USER_CONFIRMED: 0, FUZZY_MATCH: 1, USER_FLAGGED: 2, NOT_FOUND: 3, SKIPPED: 4, CANNOT_VERIFY: 5}


def _candidate_names(company: str) -> list[str]:
    """`C3 AI (C3.ai, Inc. / C3.AI UK LTD)` -> the leading name, then each
    parenthetical alternative. A plain name yields just itself."""
    head, _, rest = company.partition("(")
    names = [head.strip()] if head.strip() else []
    for chunk in re.split(r"[/,]", rest.rstrip(") ")):
        chunk = chunk.strip()
        if chunk and chunk not in names:
            names.append(chunk)
    return names or [company.strip()]


def _first_token(name: str) -> str:
    tokens = re.findall(r"[a-z0-9]+", name.lower())
    return tokens[0] if tokens else ""


def _plausible_fuzzy(verdict, names: list[str]) -> bool:
    """A fuzzy hit only counts when a registered name starts with the same
    first word as one of the posting's candidate names."""
    registered = [verdict.matched_name] if verdict.matched_name else [c.name for c in verdict.candidates]
    wanted = {_first_token(n) for n in names} - {""}
    return any(_first_token(r) in wanted for r in registered if r)


def _describe(company: str, register_conn: sqlite3.Connection) -> RowCheck:
    agency = bool(company and _AGENCY_HINT.search(company))
    if _UNDISCLOSED.search(company):
        # The posting never named the hiring employer, so any lookup would be
        # of the recruiter, not of who would sponsor you.
        return RowCheck(company=company, status=CANNOT_VERIFY, cell=f"{_LABELS[CANNOT_VERIFY]} - AGENCY? employer not named")

    names = _candidate_names(company)
    verdicts = [check_sponsor_status(register_conn, name) for name in names]
    verdict = min(verdicts, key=lambda v: _STATUS_RANK.get(v.status, 9))
    if verdict.status == FUZZY_MATCH and not _plausible_fuzzy(verdict, names):
        # The register's loose contains-match can return unrelated entries
        # ("Canterbury Cathedral" for "Edra"); surfacing those as a "similar
        # name" would mislead more than it helps.
        return RowCheck(company=company, status=NOT_FOUND, cell=f"{_LABELS[NOT_FOUND]} (no close name)" + (" - AGENCY?" if agency else ""))
    label = _LABELS.get(verdict.status, verdict.status.upper())
    detail = ""
    if verdict.status in (CONFIRMED, USER_CONFIRMED) and verdict.matched_name:
        place = f", {verdict.town_city}" if verdict.town_city else ""
        detail = f": {verdict.matched_name}{place}"
    elif verdict.status == FUZZY_MATCH:
        names = [verdict.matched_name] if verdict.matched_name else [c.name for c in verdict.candidates[:2]]
        names = [n for n in names if n]
        detail = f": {' / '.join(names)}" if names else ""
    cell = label + detail
    if agency:
        cell += " - AGENCY?"
    return RowCheck(company=company, status=verdict.status, cell=cell)


def annotate_digest(markdown: str, register_conn: sqlite3.Connection) -> tuple[str, list[RowCheck]]:
    """Return `markdown` with a `Local register check` column added to its
    first pipe table (every other line is passed through untouched), plus the
    per-row results. A digest with no table, or a table without a `Company`
    column, is returned unchanged with an empty result list."""
    lines = markdown.splitlines()
    out: list[str] = []
    results: list[RowCheck] = []
    company_idx: int | None = None
    in_table = False
    table_done = False

    for line in lines:
        is_row = line.lstrip().startswith("|")
        if table_done or not is_row:
            if in_table:
                in_table, table_done = False, True
            out.append(line)
            continue

        cells = _split_row(line)
        if not in_table:
            in_table = True
            lowered = [c.lower() for c in cells]
            company_idx = lowered.index("company") if "company" in lowered else None
            if company_idx is None:
                table_done = True
                out.append(line)
                continue
            out.append(line.rstrip() + f" {NEW_COLUMN} |")
        elif _is_separator(cells):
            out.append(line.rstrip() + " --- |")
        else:
            company = cells[company_idx] if company_idx < len(cells) else ""
            check = _describe(company, register_conn)
            results.append(check)
            out.append(line.rstrip() + f" {check.cell} |")

    text = "\n".join(out)
    if markdown.endswith("\n"):
        text += "\n"
    if results:
        text += FOOTER
    return text, results


def annotate_csv(text: str, register_conn: sqlite3.Connection) -> tuple[str, list[RowCheck]]:
    """CSV twin of `annotate_digest`, for a digest exported from the Google
    Sheet the routine writes (File > Download > CSV). Adds the same
    `Local register check` column; a CSV with no `Company` column is returned
    unchanged with an empty result list."""
    rows = list(csv.reader(io.StringIO(text)))
    if not rows:
        return text, []
    header = [cell.strip().lower() for cell in rows[0]]
    if "company" not in header:
        return text, []
    company_idx = header.index("company")

    results: list[RowCheck] = []
    out_rows = [rows[0] + [NEW_COLUMN]]
    for row in rows[1:]:
        if not any(cell.strip() for cell in row):
            continue
        company = row[company_idx].strip() if company_idx < len(row) else ""
        check = _describe(company, register_conn)
        results.append(check)
        out_rows.append(row + [""] * (len(rows[0]) - len(row)) + [check.cell])

    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="\n").writerows(out_rows)
    return buffer.getvalue(), results
