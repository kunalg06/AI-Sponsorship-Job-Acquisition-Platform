"""Phase 4 job workflow: paste-text intake, duplicate review, sponsor / salary /
match stages, and digest import. Linear and deterministic: each stage is a plain
function call whose result and failure are recorded on the job row. Nothing here
decides legal eligibility - it records what each check found and what is still
unresolved."""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import urllib.parse
from datetime import datetime, timezone
from typing import Optional

from jobs.db import (
    connect as connect_jobs,
    get_job,
    insert_job,
    set_pipeline_fields,
    update_match_verdict,
    update_salary_verdict,
    update_sponsor_verdict,
)
from jobs.extract import JobExtraction, extract_job
from jobs.match_score import MATCH_THRESHOLD, PROMPT_VERSION as MATCH_PROMPT_VERSION, match_verdict, score_job_match
from jobs.sponsor_check import check_sponsor_status
from jobs.sponsorship_statement import sponsorship_statement
from llm_provider import LLMProvider
from register.db import connect as connect_register
from resume.db import connect as connect_profile, get_latest_profile
from services.settings import Settings

MIN_TEXT_CHARS = 40
MAX_TEXT_CHARS = 60_000

# Stage names follow SPEC section 8.
RECEIVED, EXTRACTED = "RECEIVED", "EXTRACTED"
SPONSOR_CHECKED, SALARY_CHECKED, MATCH_SCORED = "SPONSOR_CHECKED", "SALARY_CHECKED", "MATCH_SCORED"
READY_FOR_USER_REVIEW, REVIEW_REQUIRED = "READY_FOR_USER_REVIEW", "REVIEW_REQUIRED"
DEDUPLICATION_REVIEW = "DEDUPLICATION_REVIEW"

DISCLAIMER = (
    "These checks are informational and are not legal advice. A sponsor-register match shows the organisation "
    "holds a licence, not that it will sponsor this vacancy. The salary shown is only what the posting states."
)


class IntakeError(Exception):
    """User-correctable or retryable problem; `retryable` tells the UI which."""

    def __init__(self, message: str, *, category: str, retryable: bool):
        super().__init__(message)
        self.category = category
        self.retryable = retryable


# --------------------------------------------------------------------------- normalisation

_LEGAL_SUFFIX = re.compile(r"\b(limited|ltd|plc|llp|inc|llc|uk|group|holdings)\b")
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "gclid", "fbclid", "trk", "refid"}


def _norm(value: Optional[str], *, strip_legal: bool = False) -> str:
    text = (value or "").lower()
    if strip_legal:
        text = _LEGAL_SUFFIX.sub(" ", text)
    return _NON_ALNUM.sub(" ", text).strip()


def canonical_url(url: Optional[str]) -> str:
    """Scheme/host lowercased, tracking params and fragment dropped. Empty when not an http(s) URL."""
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    query = urllib.parse.urlencode(
        sorted((k, v) for k, v in urllib.parse.parse_qsl(parts.query) if k.lower() not in _TRACKING_PARAMS)
    )
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc.lower(), parts.path.rstrip("/"), query, ""))


def fingerprint(company: Optional[str], title: Optional[str], location: Optional[str], url: Optional[str] = None) -> str:
    return "|".join([_norm(company, strip_legal=True), _norm(title), _norm(location), canonical_url(url)])


def _company_title_key(company: Optional[str], title: Optional[str]) -> str:
    return f"{_norm(company, strip_legal=True)}|{_norm(title)}"


def find_duplicates(conn: sqlite3.Connection, company: Optional[str], title: Optional[str], location: Optional[str], url: Optional[str]) -> list[dict]:
    """Likely duplicates: same fingerprint, same canonical URL, or same company+title.
    Same-company-different-title is deliberately not a duplicate. Needs a named company
    for the company+title rule so unnamed postings are never merged by title alone."""
    fp = fingerprint(company, title, location, url)
    key = _company_title_key(company, title)
    canon = canonical_url(url)
    found = []
    for row in conn.execute(
        "SELECT id, job_title, company_name, location, apply_url, fingerprint, workflow_stage, created_at FROM jobs"
    ):
        same_fp = row["fingerprint"] == fp and fp != "|||"
        same_url = bool(canon) and canonical_url(row["apply_url"]) == canon
        same_ct = bool(_norm(company)) and _company_title_key(row["company_name"], row["job_title"]) == key
        if same_fp or same_url or same_ct:
            found.append(
                {
                    "id": row["id"],
                    "job_title": row["job_title"],
                    "company_name": row["company_name"],
                    "location": row["location"],
                    "workflow_stage": row["workflow_stage"],
                    "created_at": row["created_at"],
                    "reason": "same URL" if same_url else ("same employer, role and location" if same_fp else "same employer and role"),
                }
            )
    return found


# --------------------------------------------------------------------------- helpers


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _record_stage(conn, job_id: int, stage: str, error: Optional[dict] = None) -> None:
    set_pipeline_fields(conn, job_id, workflow_stage=stage, stage_error=json.dumps(error) if error else None)


def _error(stage: str, category: str, message: str, retryable: bool) -> dict:
    return {"stage": stage, "category": category, "message": message, "retryable": retryable, "at": _now()}


def _jobs_conn(settings: Settings) -> sqlite3.Connection:
    return connect_jobs(settings.jobs_db)


# --------------------------------------------------------------------------- intake


def intake_text(
    settings: Settings,
    raw_text: str,
    *,
    apply_url: Optional[str] = None,
    extraction: Optional[JobExtraction] = None,
    confirm_new: bool = False,
    provider: Optional[LLMProvider] = None,
) -> dict:
    """Paste-text intake. Returns {"outcome": "created", ...} or
    {"outcome": "duplicate_review", "duplicates": [...], "extraction": {...}}; in the second
    case nothing is stored until the caller resubmits with the returned extraction and
    confirm_new=True (no second LLM call). The URL is kept as a reference and never fetched."""
    text = (raw_text or "").strip()
    if len(text) < MIN_TEXT_CHARS:
        raise IntakeError("Paste the full job posting text (too short to extract).", category="invalid_input", retryable=False)
    if len(text) > MAX_TEXT_CHARS:
        raise IntakeError(f"Posting is longer than {MAX_TEXT_CHARS:,} characters.", category="invalid_input", retryable=False)
    if apply_url and not canonical_url(apply_url):
        raise IntakeError("Application URL must start with http:// or https://.", category="invalid_input", retryable=False)

    if extraction is None:
        try:
            extraction = extract_job(text, provider=provider)
        except SystemExit as exc:  # extract_job's UI-facing convention
            raise IntakeError(str(exc), category="llm_unavailable", retryable=True) from exc

    conn = _jobs_conn(settings)
    try:
        dupes = find_duplicates(conn, extraction.company_name or extraction.employer_name_for_sponsor_check, extraction.job_title, extraction.location, apply_url)
        if dupes and not confirm_new:
            return {"outcome": "duplicate_review", "duplicates": dupes, "extraction": extraction.model_dump()}
        job_id = insert_job(conn, text, extraction, apply_url=apply_url or None)
        set_pipeline_fields(
            conn,
            job_id,
            fingerprint=fingerprint(extraction.company_name or extraction.employer_name_for_sponsor_check, extraction.job_title, extraction.location, apply_url),
        )
        _record_stage(conn, job_id, EXTRACTED)
    finally:
        conn.close()
    return {"outcome": "created", "job_id": job_id, "extraction": extraction.model_dump()}


# --------------------------------------------------------------------------- pipeline


def run_pipeline(settings: Settings, job_id: int, *, provider: Optional[LLMProvider] = None, skip_match: bool = False) -> dict:
    """Sponsor -> salary -> match, in order. A failing stage is recorded with its category and
    retryability and later stages still run if they do not depend on it (match scoring is the only
    LLM stage). Safe to call again: it recomputes every stage."""
    conn = _jobs_conn(settings)
    try:
        job = get_job(conn, job_id)
        if job is None:
            raise LookupError(f"No job with id {job_id}")

        # Each stage records when it started (here) and when it finished (`*_checked_at`, written by the
        # update_* call); a failure records its own time in the error. SPEC NFR-02.
        set_pipeline_fields(conn, job_id, sponsor_started_at=_now())
        register = connect_register(settings.sponsors_db)
        try:
            verdict = check_sponsor_status(register, job["employer_name_for_sponsor_check"])
        finally:
            register.close()
        update_sponsor_verdict(
            conn, job_id, status=verdict.status, reason=verdict.reason, matched_name=verdict.matched_name,
            rating=verdict.rating, route=verdict.route, town_city=verdict.town_city, county=verdict.county,
        )
        _record_stage(conn, job_id, SPONSOR_CHECKED)

        # Salary is whatever the posting states, verbatim; blank when it does not. No threshold
        # table or SOC guess is applied (the old table had no recorded source or version date).
        set_pipeline_fields(conn, job_id, salary_started_at=_now())
        salary_text = (job["salary_raw"] or "").strip()
        update_salary_verdict(
            conn, job_id, status="stated" if salary_text else None, reason=None, offered=None,
            threshold=None, soc_code=None, soc_job_type=None,
        )
        _record_stage(conn, job_id, SALARY_CHECKED)

        error = None
        if not skip_match:
            error = _score_match(settings, conn, job, provider)
        stage = READY_FOR_USER_REVIEW
        if error is None and not skip_match:
            _record_stage(conn, job_id, MATCH_SCORED)
        if error is not None:
            _record_stage(conn, job_id, SALARY_CHECKED, error)
        elif unresolved_fields(get_job(conn, job_id)):
            stage = REVIEW_REQUIRED
        if error is None:
            _record_stage(conn, job_id, stage)
    finally:
        conn.close()
    return job_detail(settings, job_id)


def _score_match(settings: Settings, conn, job, provider) -> Optional[dict]:
    profile_conn = connect_profile(settings.profile_db)
    try:
        profile = get_latest_profile(profile_conn)
    finally:
        profile_conn.close()
    if profile is None:
        return None  # leaves match_score NULL: absence of information, shown as unresolved
    set_pipeline_fields(conn, job["id"], match_started_at=_now())
    try:
        result = score_job_match(job["raw_text"], profile, provider=provider)
    except SystemExit as exc:
        return _error("match", "llm_unavailable", str(exc), retryable=True)
    update_match_verdict(
        conn, job["id"], score=result.score, verdict=match_verdict(result.score),
        matched_skills=result.matched_skills, missing_skills=result.missing_skills, reasoning=result.reasoning,
    )
    return None


def unresolved_fields(job) -> list[str]:
    """What a human still has to look at. Missing is never filled in."""
    out = []
    if not (job["employer_name_for_sponsor_check"] or "").strip():
        out.append("Employer is not identified (agency posting or redacted client).")
    if job["sponsor_status"] == "fuzzy_match":
        out.append("Sponsor register match is approximate; compare the candidate and location yourself.")
    elif job["sponsor_status"] == "cannot_verify" and not job["sponsor_override"]:
        out.append("Sponsor status cannot be verified. Use the sponsor override if you have confirmed it yourself or the role is outside the UK.")
    if not job["location"]:
        out.append("Location not stated.")
    if job["match_score"] is None:
        out.append("Not scored against your profile (no profile, no description, or the model was unavailable).")
    return out


# --------------------------------------------------------------------------- sponsor override

OVERRIDE_KINDS = ("confirmed", "not_applicable")


def set_sponsor_override(settings: Settings, job_id: int, kind: str, note: Optional[str] = None) -> dict:
    """Record the user's own decision about sponsorship for ONE job, kept apart from the register
    verdict (which a re-run never touches). `confirmed`: the user verified sponsorship another way.
    `not_applicable`: the UK register does not apply (role in another country, no sponsorship needed).
    `clear` removes it. Never blocks applying; it only changes how the job is labelled."""
    from datetime import datetime, timezone

    if kind != "clear" and kind not in OVERRIDE_KINDS:
        raise IntakeError("Unknown override. Use confirmed, not_applicable or clear.", category="invalid_input", retryable=False)
    note = (note or "").strip()[:500] or None
    conn = _jobs_conn(settings)
    try:
        if get_job(conn, job_id) is None:
            raise LookupError(f"No job with id {job_id}")
        if kind == "clear":
            set_pipeline_fields(conn, job_id, sponsor_override=None, sponsor_override_note=None, sponsor_override_at=None)
        else:
            set_pipeline_fields(
                conn, job_id, sponsor_override=kind, sponsor_override_note=note,
                sponsor_override_at=datetime.now(timezone.utc).isoformat(),
            )
        job = get_job(conn, job_id)
        stage_unresolved = unresolved_fields(job)
        if job["workflow_stage"] in (REVIEW_REQUIRED, READY_FOR_USER_REVIEW):
            _record_stage(conn, job_id, REVIEW_REQUIRED if stage_unresolved else READY_FOR_USER_REVIEW)
    finally:
        conn.close()
    return job_detail(settings, job_id)


# --------------------------------------------------------------------------- read models


def _loads(value) -> list:
    try:
        return json.loads(value) if value else []
    except (TypeError, ValueError):
        return []


def list_jobs(settings: Settings, limit: int = 100) -> list[dict]:
    conn = _jobs_conn(settings)
    try:
        rows = conn.execute(
            """SELECT id, job_title, company_name, location, source, apply_url, workflow_stage, sponsor_status,
                      salary_raw, match_score, imported_match_score, applied_status, sponsor_override, created_at, raw_text
               FROM jobs ORDER BY id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        return [with_sponsorship_flag(dict(r)) for r in rows]
    finally:
        conn.close()


def with_sponsorship_flag(row: dict) -> dict:
    """Swap a list row's posting text for what it says about sponsorship (the level only)."""
    found = sponsorship_statement(row.pop("raw_text"))
    row["sponsorship_flag"] = found["level"] if found else None
    return row


def job_detail(settings: Settings, job_id: int) -> Optional[dict]:
    conn = _jobs_conn(settings)
    try:
        job = get_job(conn, job_id)
        if job is None:
            return None
        error = None
        if job["stage_error"]:
            try:
                error = json.loads(job["stage_error"])
            except ValueError:
                error = {"message": job["stage_error"]}
        return {
            "id": job["id"],
            "workflow_stage": job["workflow_stage"],
            "applied_status": job["applied_status"],
            "stage_error": error,
            "created_at": job["created_at"],
            "source": job["source"],
            "apply_url": job["apply_url"],
            "extracted": {
                "job_title": job["job_title"], "company_name": job["company_name"],
                "is_agency_posting": bool(job["is_agency_posting"]), "agency_name": job["agency_name"],
                "client_name": job["client_name"], "recruiter_name": job["recruiter_name"],
                "recruiter_contact": job["recruiter_contact"], "location": job["location"],
                "salary_raw": job["salary_raw"],
                "employer_name_for_sponsor_check": job["employer_name_for_sponsor_check"],
            },
            "sponsor": {
                "status": job["sponsor_status"], "reason": job["sponsor_reason"], "matched_name": job["sponsor_matched_name"],
                "rating": job["sponsor_rating"], "route": job["sponsor_route"],
                "town_city": job["sponsor_matched_town_city"], "county": job["sponsor_matched_county"],
                "checked_at": job["sponsor_checked_at"],
            },
            # What the advert itself says; the register result above is about the employer only.
            "sponsorship_statement": sponsorship_statement(job["raw_text"]),
            "salary": {"text": (job["salary_raw"] or "").strip() or None},
            # When each stage started and finished (null until it has run). A failed stage has a start and
            # no finish; its failure time is stage_error.at.
            "stage_times": {
                "sponsor": {"started_at": job["sponsor_started_at"], "finished_at": job["sponsor_checked_at"]},
                "salary": {"started_at": job["salary_started_at"], "finished_at": job["salary_checked_at"]},
                "match": {"started_at": job["match_started_at"], "finished_at": job["match_checked_at"]},
            },
            "sponsor_override": {
                "kind": job["sponsor_override"], "note": job["sponsor_override_note"], "at": job["sponsor_override_at"],
            } if job["sponsor_override"] else None,
            "match": {
                "score": job["match_score"], "verdict": job["match_verdict"], "threshold": MATCH_THRESHOLD,
                "method": MATCH_PROMPT_VERSION,
                "matched_skills": _loads(job["match_matched_skills"]), "missing_skills": _loads(job["match_missing_skills"]),
                "reasoning": job["match_reasoning"], "checked_at": job["match_checked_at"],
            },
            "imported": {
                "match_score": job["imported_match_score"], "sponsor_status": job["imported_sponsor_status"],
                "notes": job["imported_notes"], "row": json.loads(job["imported_row"]) if job["imported_row"] else None,
            },
            "unresolved": unresolved_fields(job),
            "raw_text": job["raw_text"],
            "disclaimer": DISCLAIMER,
        }
    finally:
        conn.close()


# --------------------------------------------------------------------------- digest import

_COLUMNS = {
    "match": "match_pct", "match %": "match_pct", "company": "company", "role title": "title", "role": "title",
    "location": "location", "sponsor status": "sponsor_status", "posted date": "posted", "days since posted": "days_since",
    "salary": "salary", "apply": "apply", "job url": "url", "date found": "found", "notes": "notes",
}
_REQUIRED = ("company", "title")


def _parse_percent(value) -> Optional[int]:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip().rstrip("%").strip()
    try:
        number = float(text)
    except ValueError:
        return None
    if "%" not in str(value) and 0 < number <= 1:
        number *= 100  # spreadsheet stored 0.85 for 85%
    return int(round(number)) if 0 <= number <= 100 else None


def _read_rows(filename: str, content: bytes) -> tuple[list[str], list[tuple[int, list]]]:
    """(header, [(file row number, cells)]). Fully blank rows are dropped but numbering keeps the
    original file positions, so the import report points at the right line."""
    name = filename.lower()
    if name.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
    elif name.endswith(".xlsx"):
        try:
            import openpyxl
        except ImportError as exc:
            raise IntakeError(
                "Reading .xlsx needs the optional 'openpyxl' package (uv sync --extra xlsx). "
                "Alternatively export the sheet as CSV and import that.",
                category="missing_dependency", retryable=False,
            ) from exc
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001 - any corrupt-file failure is the same user message
            raise IntakeError(f"Could not open the spreadsheet: {exc}", category="invalid_input", retryable=False) from exc
        rows = [["" if c is None else c for c in r] for r in wb.worksheets[0].iter_rows(values_only=True)]
    else:
        raise IntakeError("Import a .csv or .xlsx file.", category="invalid_input", retryable=False)
    numbered = [(n, r) for n, r in enumerate(rows, start=1) if any(str(c).strip() for c in r)]
    if not numbered:
        raise IntakeError("The file has no rows.", category="invalid_input", retryable=False)
    return [str(c).strip() for c in numbered[0][1]], numbered[1:]


def import_digest(settings: Settings, filename: str, content: bytes) -> dict:
    """Import a job-digest sheet. Source values are preserved verbatim on the job
    (`imported_*`, `imported_row`); the sheet's match % and sponsor status are kept separate from
    this platform's own results, and the sponsor/salary checks run fresh. Nothing is overwritten:
    rows matching an existing job are reported as duplicates and skipped."""
    headers, rows = _read_rows(filename, content)
    index = {}
    for position, header in enumerate(headers):
        key = _COLUMNS.get(header.lower())
        if key and key not in index:
            index[key] = position
    missing_required = [c for c in _REQUIRED if c not in index]
    report = {
        "file": filename, "rows_read": len(rows), "imported": [], "duplicates": [], "skipped": [],
        "missing_columns": [h for h in ("Match %", "Company", "Role Title", "Location", "Sponsor Status", "Salary", "Job URL", "Notes") if h.lower() not in {x.lower() for x in headers}],
        "unrecognised_columns": [h for h in headers if h and h.lower() not in _COLUMNS],
    }
    if missing_required:
        raise IntakeError(
            "Missing required column(s): " + ", ".join("Company" if c == "company" else "Role Title" for c in missing_required) + ".",
            category="invalid_input", retryable=False,
        )

    def cell(row, key) -> Optional[str]:
        i = index.get(key)
        if i is None or i >= len(row):
            return None
        value = str(row[i]).strip() if row[i] is not None else ""
        return value or None

    conn = _jobs_conn(settings)
    try:
        for n, row in rows:
            company, title = cell(row, "company"), cell(row, "title")
            if not company or not title:
                report["skipped"].append({"row": n, "reason": "Company or Role Title is blank."})
                continue
            url = cell(row, "url") or cell(row, "apply")
            apply_url = url if canonical_url(url) else None
            extraction = JobExtraction(
                job_title=title, company_name=company, is_agency_posting=False,
                location=cell(row, "location"), salary_raw=cell(row, "salary"), employer_name_for_sponsor_check=company,
            )
            dupes = find_duplicates(conn, company, title, extraction.location, apply_url)
            if dupes:
                report["duplicates"].append({"row": n, "company": company, "title": title, "existing_job_id": dupes[0]["id"]})
                continue
            source_row = {h: ("" if i >= len(row) or row[i] is None else str(row[i])) for i, h in enumerate(headers) if h}
            raw_text = "\n".join(f"{k}: {v}" for k, v in source_row.items() if v)
            fp = fingerprint(company, title, extraction.location, apply_url)
            job_id = insert_job(
                conn, raw_text, extraction, source="digest", source_job_id=f"digest:{fp}",
                source_posted_at=cell(row, "posted"), apply_url=apply_url,
            )
            set_pipeline_fields(
                conn, job_id, fingerprint=fp, imported_match_score=_parse_percent(cell(row, "match_pct")),
                imported_sponsor_status=cell(row, "sponsor_status"), imported_notes=cell(row, "notes"),
                imported_row=json.dumps(source_row),
            )
            _record_stage(conn, job_id, EXTRACTED)
            report["imported"].append({"row": n, "job_id": job_id, "company": company, "title": title})
    finally:
        conn.close()
    for item in report["imported"]:
        run_pipeline(settings, item["job_id"], skip_match=True)  # digest rows carry no description to score
    return report
