"""Phase 5: generated documents (resume, ATS text, cover letter, outreach drafts),
application tracking and reminders, roadmap actions.

Nothing here sends anything anywhere. Every generated file is a draft the user
reviews and submits themselves. Generation is cached on a content hash so an
unchanged resume + job + prompt + model never calls the model again, and every
generated version stays in history."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import sys
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from jobs.db import connect as connect_jobs, get_job, mark_reminders_sent_through, set_pipeline_fields, update_tailoring
from jobs.docx_tailor import (
    TARGETED_PROMPT_VERSION as DOCX_PROMPT_VERSION,
    build_tailored_docx,
    estimate_page_risk,
    extract_paragraphs,
    generate_targeted_edits,
    select_rewrite_candidates,
    write_plain_docx,
)
from jobs.grounding import GROUNDING_VERSION
from jobs.pdf_export import PdfConversionError, convert_docx_to_pdf
from jobs.outreach import CHANNELS, LINKEDIN_NOTE_MAX_CHARS, OutreachLengthError, PROMPT_VERSION as OUTREACH_PROMPT_VERSION, draft_outreach_message
from jobs.outreach_db import ensure_schema as ensure_outreach_schema, insert_contact, insert_outreach_message, list_outreach_messages, mark_outreach_write_failed
from jobs.tailor import COVER_PROMPT_VERSION as TAILOR_PROMPT_VERSION, generate_cover_letter, job_block
from jobs.tracker import REMINDER_DAYS, due_milestone
from llm_provider import LLMProvider, get_provider
from mcp_server.tools import ensure_audit_table, record_job_deletion
from resume.db import connect as connect_profile, get_latest_narrative, get_latest_profile, get_latest_raw_resume_text
from roadmap import db as roadmap_db
from services.jobs import IntakeError, with_sponsorship_flag
from services.settings import Settings

DOCUMENTS_GENERATED = "DOCUMENTS_GENERATED"
APPLIED_STAGE, DISCARDED_STAGE = "APPLIED", "DISCARDED"
OUTREACH_MAX_ATTEMPTS = 3
REVIEW_NOTICE = "Draft for your review. Nothing has been sent or submitted anywhere; check every claim against your real experience before use."

_SCHEMA = """
CREATE TABLE IF NOT EXISTS generated_documents (
    id INTEGER PRIMARY KEY,
    job_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    input_hash TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_version TEXT NOT NULL,
    path TEXT NOT NULL,
    notes TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_generated_documents_job ON generated_documents(job_id, input_hash);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _conn(settings: Settings) -> sqlite3.Connection:
    conn = connect_jobs(settings.jobs_db)
    conn.executescript(_SCHEMA)
    return conn


def _slug(text: Optional[str], fallback: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return slug[:40] or fallback


def _find_resume_docx(settings: Settings) -> Optional[Path]:
    if not settings.resume_dir.is_dir():
        return None
    files = sorted(p for p in settings.resume_dir.glob("*.docx") if not p.name.startswith("~$"))
    return files[0] if files else None


def _model_name(provider) -> str:
    return str(getattr(provider, "model", "unknown"))


def compute_input_hash(*, resume_text: str, template_sha: str, job_text: str, company: Optional[str], model: str) -> str:
    """Everything that changes the output: your resume text and template, the posting, the prompt
    versions, the grounding vocabulary and the model. Same inputs -> same hash -> cached documents."""
    payload = json.dumps(
        [resume_text, template_sha, job_text, company or "", TAILOR_PROMPT_VERSION, DOCX_PROMPT_VERSION, GROUNDING_VERSION, model],
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _doc_row(row) -> dict:
    d = dict(row)
    d["notes"] = json.loads(d["notes"]) if d.get("notes") else None
    d["filename"] = Path(d["path"]).name
    d.pop("path")
    return d


def list_documents(settings: Settings, job_id: int) -> list[dict]:
    conn = _conn(settings)
    try:
        rows = conn.execute("SELECT * FROM generated_documents WHERE job_id = ? ORDER BY id DESC", (job_id,)).fetchall()
        return [_doc_row(r) for r in rows]
    finally:
        conn.close()


def recent_applications(settings: Settings, limit: int = 30) -> list[dict]:
    """Jobs the user marked applied, newest first, each with the latest tailored resume / cover
    letter / ATS text that was generated for it and the folder they were saved in."""
    conn = _conn(settings)
    try:
        jobs = conn.execute(
            """SELECT id, job_title, company_name, location, salary_raw, apply_url, applied_at, sponsor_status,
                      sponsor_override, match_score, raw_text
               FROM jobs WHERE applied_status = 'applied' ORDER BY applied_at DESC, id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
        out = []
        for job in jobs:
            latest: dict[str, dict] = {}
            for row in conn.execute("SELECT * FROM generated_documents WHERE job_id = ? ORDER BY id DESC", (job["id"],)):
                if row["kind"] not in latest:
                    latest[row["kind"]] = _doc_row(row) | {"exists": Path(row["path"]).is_file()}
            folder = None
            for row in conn.execute("SELECT path FROM generated_documents WHERE job_id = ? ORDER BY id DESC LIMIT 1", (job["id"],)):
                folder = str(Path(row["path"]).parent.parent)
            out.append(with_sponsorship_flag(dict(job)) | {"documents": list(latest.values()), "folder": folder})
        return out
    finally:
        conn.close()


def document_file(settings: Settings, doc_id: int) -> Optional[Path]:
    """Path of a stored document, only if it still exists and lies inside the output directory."""
    conn = _conn(settings)
    try:
        row = conn.execute("SELECT path FROM generated_documents WHERE id = ?", (doc_id,)).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    path = Path(row["path"]).resolve()
    root = settings.generated_dir.resolve()
    if root not in path.parents or not path.is_file():
        return None
    return path


def _candidate_summary(profile, resume_text: str) -> str:
    """A compact description of the candidate for the cover letter prompt: the parsed profile when
    there is one (small, so the model reads less), otherwise the start of the resume text."""
    if profile is None:
        return resume_text[:1800]
    parts = [
        f"Name: {profile.full_name or 'not stated'}",
        f"Seniority: {profile.seniority}",
        f"Years of experience: {profile.years_experience if profile.years_experience is not None else 'not stated'} (use exactly this figure if you mention it)",
        f"Summary: {profile.summary}",
        "Core skills: " + ", ".join(profile.core_skills[:14]),
        "Recent roles: " + "; ".join(profile.past_roles[:4]),
    ]
    return "\n".join(parts)


def _job_folder(settings: Settings, job) -> Path:
    name = f"{_slug(job['company_name'], 'company')}-{_slug(job['job_title'], 'role')}-job{job['id']}"
    return settings.generated_dir / name


def _write_company_details(folder: Path, job) -> None:
    """Everything known about the company and the role, next to the tailored files."""
    sponsor = f"you marked it: {job['sponsor_override']}" if job["sponsor_override"] else (job["sponsor_status"] or "not checked")
    lines = [
        f"# {job['company_name'] or 'Employer not identified'} - {job['job_title']}", "",
        f"- Location: {job['location'] or 'not stated'}",
        f"- Salary (as stated in the posting): {(job['salary_raw'] or '').strip() or 'not stated'}",
        f"- Apply link: {job['apply_url'] or 'not recorded'}",
        f"- Sponsor status: {sponsor}",
        f"- Match score: {job['match_score'] if job['match_score'] is not None else 'not scored'}",
        f"- Recruiter: {job['recruiter_name'] or 'not stated'} {job['recruiter_contact'] or ''}".rstrip(),
        f"- Folder written: {_now()}", "",
        "Drafts only. Nothing here has been sent or submitted anywhere.",
    ]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "company_details.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "job_posting.txt").write_text(job["raw_text"], encoding="utf-8")


def generate_documents(settings: Settings, job_id: int, *, force: bool = False, provider: Optional[LLMProvider] = None) -> dict:
    """Tailored resume (.docx and a PDF with the same formatting) and cover letter (PDF).
    Returns {"cached": bool, "documents": [...], "evidence_notes", "portfolio_gaps", "warnings", "notice"}.

    Two short model calls (a ~170 word cover letter; a handful of resume paragraph rewrites). The ATS
    text is read back from the finished Word file, so no model time is spent on it."""
    started = time.monotonic()
    # OLLAMA_DOCS_MODEL lets the two short writing calls use a model that fits fully on the GPU,
    # while extraction and matching keep OLLAMA_MODEL.
    provider = provider or get_provider(float(os.environ.get("OLLAMA_DOCS_TIMEOUT_S", "600")), os.environ.get("OLLAMA_DOCS_MODEL") or None)
    conn = _conn(settings)
    try:
        job = get_job(conn, job_id)
        if job is None:
            raise LookupError(f"No job with id {job_id}")

        profile_conn = connect_profile(settings.profile_db)
        try:
            resume_text = get_latest_raw_resume_text(profile_conn)
            profile = get_latest_profile(profile_conn)
        finally:
            profile_conn.close()
        if not resume_text:
            raise IntakeError("No resume on file yet. Upload your CV on the Profile page first.", category="missing_profile", retryable=False)

        template = _find_resume_docx(settings)
        template_sha = hashlib.sha256(template.read_bytes()).hexdigest() if template else "no-template"
        input_hash = compute_input_hash(
            resume_text=resume_text, template_sha=template_sha, job_text=job["raw_text"],
            company=job["company_name"], model=_model_name(provider),
        )

        if not force:
            cached = conn.execute(
                "SELECT * FROM generated_documents WHERE job_id = ? AND input_hash = ? ORDER BY id DESC", (job_id, input_hash)
            ).fetchall()
            latest = {}
            for row in cached:
                latest.setdefault(row["kind"], row)
            if latest and all(Path(r["path"]).is_file() for r in latest.values()):
                meta = _stored_meta(job)
                return {"cached": True, "documents": [_doc_row(r) for r in latest.values()], **meta, "notice": REVIEW_NOTICE}

        warnings: list[str] = []
        missing_skills: list[str] = []
        edits: dict[int, str] = {}
        paragraphs = extract_paragraphs(template) if template else []
        try:
            cover_letter = generate_cover_letter(
                job["raw_text"], job["company_name"], _candidate_summary(profile, resume_text), provider=provider
            )
            if template:
                # The resume is the evidence a rewrite is checked against: its text plus the base template's own
                # text (the same CV, in case the extracted text is lossy). The parsed profile is a model's
                # reading of that same text, so it can only add a skill the resume does not show.
                support_text = "\n".join([resume_text, *(p.text for p in paragraphs)])
                edits, missing_skills, edit_warnings = generate_targeted_edits(
                    select_rewrite_candidates(paragraphs, job["raw_text"]),
                    job_block(job["raw_text"], job["company_name"]), provider=provider,
                    support_text=support_text, posting_text=job["raw_text"],
                )
                warnings.extend(edit_warnings)
        except SystemExit as exc:
            raise IntakeError(str(exc), category="llm_unavailable", retryable=True) from exc

        if get_job(conn, job_id) is None:  # deleted while the model was working: write nothing
            raise JobNotFound(f"Job {job_id} was deleted while its documents were being generated")
        job_folder = _job_folder(settings, job)
        _write_company_details(job_folder, job)
        out_dir = job_folder / input_hash[:10]
        out_dir.mkdir(parents=True, exist_ok=True)
        files: list[tuple[str, Path]] = []

        cover_path = out_dir / "cover_letter.docx"
        write_plain_docx(cover_letter, cover_path)
        cover_pdf = _to_pdf(cover_path, "cover letter", warnings)
        files.append(("cover_letter_docx", cover_path))
        if cover_pdf:
            files.append(("cover_letter_pdf", cover_pdf))

        page_risk = None
        if template:
            resume_path = out_dir / "resume.docx"
            build_tailored_docx(template, edits, resume_path)
            files.append(("resume_docx", resume_path))
            ats_text = "\n".join(edits.get(p.index, p.text) for p in paragraphs)
            page_risk = estimate_page_risk(template, edits)
            if page_risk:
                warnings.append(page_risk)
            if not edits:
                warnings.append("The model proposed no resume changes that were safe to apply, so the resume keeps your original wording.")
            resume_pdf = _to_pdf(resume_path, "resume", warnings)  # same layout as the Word file
        else:
            ats_text = resume_text
            warnings.append("No base resume .docx on file, so the resume is plain text without your formatting. Upload a .docx CV on the Profile page to get a formatted tailored resume.")
            plain_path = out_dir / "resume_plain.docx"
            write_plain_docx(ats_text, plain_path)
            resume_pdf = _to_pdf(plain_path, "resume", warnings)
        if resume_pdf:
            files.append(("resume_pdf", resume_pdf))
        else:  # PDF conversion unavailable: keep a plain-text copy so there is always an ATS-safe file
            ats_path = out_dir / "resume_ats.txt"
            ats_path.write_text(ats_text, encoding="utf-8")
            files.append(("resume_ats_txt", ats_path))

        seconds = round(time.monotonic() - started, 1)
        evidence = [f"{len(edits)} resume paragraph(s) reworded; the rest are unchanged."]
        notes = json.dumps({"evidence_notes": evidence, "portfolio_gaps": missing_skills, "warnings": warnings, "seconds": seconds})
        model = _model_name(provider)
        with conn:
            if get_job(conn, job_id) is None:  # deleted in the last moments: do not leave files for a reused id
                _rmtree(job_folder)
                raise JobNotFound(f"Job {job_id} was deleted while its documents were being generated")
            for kind, path in files:
                conn.execute(
                    "INSERT INTO generated_documents (job_id, kind, input_hash, model, prompt_version, path, notes, created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (job_id, kind, input_hash, model, f"{TAILOR_PROMPT_VERSION}+{DOCX_PROMPT_VERSION}+{GROUNDING_VERSION}", str(path), notes, _now()),
                )
        update_tailoring(
            conn, job_id, tailor_hash=input_hash, evidence_notes=evidence,
            portfolio_gaps=missing_skills, page_risk_warning=page_risk,
        )
        set_pipeline_fields(conn, job_id, workflow_stage=DOCUMENTS_GENERATED, stage_error=None)
        rows = conn.execute("SELECT * FROM generated_documents WHERE job_id = ? AND input_hash = ? ORDER BY id DESC", (job_id, input_hash)).fetchall()
        docs = {}
        for r in rows:
            docs.setdefault(r["kind"], r)
        return {
            "cached": False, "documents": [_doc_row(r) for r in docs.values()],
            "evidence_notes": evidence, "portfolio_gaps": missing_skills,
            "warnings": warnings, "notice": REVIEW_NOTICE, "seconds": seconds,
        }
    finally:
        conn.close()


def _to_pdf(docx_path: Path, label: str, warnings: list[str]) -> Optional[Path]:
    """Word -> PDF through LibreOffice (layout is kept). A failure is a warning, not an error: the
    Word file is still delivered."""
    try:
        return convert_docx_to_pdf(docx_path, timeout=90.0)
    except PdfConversionError as exc:
        warnings.append(f"Could not make a PDF of the {label} ({exc}). Install LibreOffice to get PDFs; the Word file is still available.")
        return None


def _stored_meta(job) -> dict:
    def loads(v):
        try:
            return json.loads(v) if v else []
        except ValueError:
            return []

    warnings = [job["tailor_page_risk_warning"]] if job["tailor_page_risk_warning"] else []
    return {"evidence_notes": loads(job["tailor_evidence_notes"]), "portfolio_gaps": loads(job["tailor_portfolio_gaps"]), "warnings": warnings}


# --------------------------------------------------------------------------- outreach


def draft_outreach(
    settings: Settings, job_id: int, *, channel: str, contact_name: str, contact_title: Optional[str] = None,
    contact_email: Optional[str] = None, contact_linkedin_url: Optional[str] = None, purpose: Optional[str] = None,
    provider: Optional[LLMProvider] = None,
) -> dict:
    """Draft only. The contact details are what you typed in; nothing is looked up or sent."""
    if channel not in CHANNELS:
        raise IntakeError(f"Channel must be one of {sorted(CHANNELS)}.", category="invalid_input", retryable=False)
    if not contact_name.strip():
        raise IntakeError("Contact name is required.", category="invalid_input", retryable=False)
    conn = _conn(settings)
    try:
        job = get_job(conn, job_id)
        if job is None:
            raise LookupError(f"No job with id {job_id}")
        profile_conn = connect_profile(settings.profile_db)
        try:
            resume_text = get_latest_raw_resume_text(profile_conn)
            narrative = get_latest_narrative(profile_conn)
        finally:
            profile_conn.close()
        if not resume_text or not narrative:
            raise IntakeError("A resume and a narrative core must be saved in the profile before drafting outreach.", category="missing_profile", retryable=False)
        draft = None
        hint = purpose
        for attempt in range(OUTREACH_MAX_ATTEMPTS):
            try:
                draft = draft_outreach_message(
                    channel, job["raw_text"], job["company_name"], contact_name.strip(), contact_title, narrative, resume_text,
                    purpose=hint, provider=provider,
                )
                break
            except OutreachLengthError as exc:
                # Never truncate: ask again, saying how far over the limit the last attempt was.
                hint = (
                    f"{purpose or 'Express genuine interest in the role.'} IMPORTANT: your previous draft was "
                    f"{exc.char_count} characters. The hard limit is {exc.limit}. Write at most {exc.limit - 50} characters, one short sentence or two."
                )
                if attempt == OUTREACH_MAX_ATTEMPTS - 1:
                    raise IntakeError(
                        f"The model kept exceeding the {exc.limit}-character limit (last attempt {exc.char_count}), so nothing was saved. Try again or write it yourself.",
                        category="length_exceeded", retryable=True,
                    ) from exc
            except SystemExit as exc:
                raise IntakeError(str(exc), category="llm_unavailable", retryable=True) from exc

        ensure_outreach_schema(conn)
        contact_id = insert_contact(conn, job_id, contact_name.strip(), title=contact_title, linkedin_url=contact_linkedin_url, email=contact_email)
        message_id = insert_outreach_message(conn, job_id, contact_id=contact_id, contact_name=contact_name.strip(), channel=channel, message=draft.message)
        path = _outreach_path(settings, job, message_id, channel)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(draft.message, encoding="utf-8")
        except OSError as exc:
            mark_outreach_write_failed(conn, message_id)
            raise IntakeError(f"Could not save the draft file: {exc}", category="storage", retryable=True) from exc
        return {"id": message_id, "channel": channel, "contact_name": contact_name.strip(), "message": draft.message,
                "char_count": len(draft.message), "limit": LINKEDIN_NOTE_MAX_CHARS if channel == "linkedin_note" else None, "notice": REVIEW_NOTICE}
    finally:
        conn.close()


def _outreach_path(settings: Settings, job, message_id: int, channel: str) -> Path:
    return settings.generated_dir / "outreach" / f"job{job['id']}-{_slug(job['company_name'], 'company')}" / f"{channel}_{message_id}.txt"


def list_outreach(settings: Settings, job_id: int) -> list[dict]:
    conn = _conn(settings)
    try:
        job = get_job(conn, job_id)
        if job is None:
            raise LookupError(f"No job with id {job_id}")
        ensure_outreach_schema(conn)
        out = []
        for row in list_outreach_messages(conn, job_id):
            path = _outreach_path(settings, job, row["id"], row["channel"])
            text = path.read_text(encoding="utf-8") if path.is_file() else None
            out.append({"id": row["id"], "channel": row["channel"], "contact_name": row["contact_name"], "char_count": row["char_count"],
                        "created_at": row["created_at"], "message": text, "write_failed": bool(row["write_failed_at"])})
        return out
    finally:
        conn.close()


# --------------------------------------------------------------------------- tracking and reminders


def _stage_after_undo(conn, job_id: int) -> str:
    """Where a job sits once its Applied/Discarded decision is taken back: derived from what it has,
    never remembered. Generated documents mean DOCUMENTS_GENERATED; otherwise the job is back to
    waiting for review, flagged REVIEW_REQUIRED while a field still needs the user."""
    from services.jobs import READY_FOR_USER_REVIEW, REVIEW_REQUIRED, unresolved_fields

    if conn.execute("SELECT 1 FROM generated_documents WHERE job_id = ? LIMIT 1", (job_id,)).fetchone():
        return DOCUMENTS_GENERATED
    return REVIEW_REQUIRED if unresolved_fields(get_job(conn, job_id)) else READY_FOR_USER_REVIEW


def set_application_status(settings: Settings, job_id: int, action: str) -> dict:
    """Applied / Discarded through the same audited function MCP uses; records the stage too.
    `undo` (web app only) takes either decision back and restores a derived stage."""
    from services import core

    if action == "undo":
        row = core.undo_application(settings, job_id)
        conn = _conn(settings)
        try:
            set_pipeline_fields(conn, job_id, workflow_stage=_stage_after_undo(conn, job_id))
        finally:
            conn.close()
        return row

    row = core.track_application(settings, job_id, action)
    conn = connect_jobs(settings.jobs_db)
    try:
        set_pipeline_fields(conn, job_id, workflow_stage=APPLIED_STAGE if action == "applied" else DISCARDED_STAGE)
    finally:
        conn.close()
    return row


# --------------------------------------------------------------------------- delete

class JobNotFound(LookupError):
    """No job with that id. A subclass so the delete route can catch exactly this and let any other lookup
    bug surface as an error instead of being reported as a 404."""


def _confirmation_text(job) -> str:
    """What the user types to delete an applied job: the company, else the job title, else `job <id>`.
    Runs of whitespace (including non-breaking spaces) are collapsed, as a browser shows them."""
    company = " ".join((job["company_name"] or "").split())
    title = " ".join((job["job_title"] or "").split())
    return company or title or f"job {job['id']}"


def _same_confirmation(typed: Optional[str], expected: str) -> bool:
    def norm(text: str) -> str:
        return " ".join(unicodedata.normalize("NFC", text).split()).casefold()

    return norm(typed or "") == norm(expected)


def _job_folders(settings: Settings, job, document_paths: list[str]) -> list[Path]:
    """The folders that belong to this job, and nothing else. Only folders directly inside `generated_dir`
    whose name ends in `-job<id>` (the per-job folder, found from the current name, from each document
    row's path, and by name so a folder left under an old company/title is found too), and the outreach
    folders `generated_dir/outreach/job<id>-*`. Never a file named by a stored path, and never anything
    that resolves outside `generated_dir` (a row, symlink or junction pointing elsewhere is ignored)."""
    root = settings.generated_dir.resolve()
    job_id = job["id"]
    folders: set[Path] = set()

    candidates = [_job_folder(settings, job).resolve()]
    for raw in document_paths:
        path = Path(raw).resolve()
        if root in path.parents:
            candidates.append(path.parent.parent)
    if root.is_dir():
        candidates.extend(f.resolve() for f in root.glob(f"*-job{job_id}"))
    for folder in candidates:
        if folder.parent == root and folder.name.endswith(f"-job{job_id}") and folder.is_dir():
            folders.add(folder)

    outreach_root = root / "outreach"
    if outreach_root.is_dir():
        for folder in outreach_root.glob(f"job{job_id}-*"):
            resolved = folder.resolve()
            if resolved.parent == outreach_root and resolved.is_dir():
                folders.add(resolved)
    return sorted(folders)


def _make_writable_and_retry(func, path, _error) -> None:
    """A read-only file (for example copied from a read-only template) blocks a Windows delete although
    nothing has it open: clear the flag and try once more. A file that is really in use fails again."""
    os.chmod(path, stat.S_IWRITE)
    func(path)


def _rmtree(folder: Path) -> None:
    if sys.version_info >= (3, 12):
        shutil.rmtree(folder, onexc=_make_writable_and_retry)
    else:  # pragma: no cover - `onerror` was replaced by `onexc` in 3.12
        shutil.rmtree(folder, onerror=_make_writable_and_retry)


def _remove_job_files(folders: list[Path]) -> int:
    """Delete the folders, returning how many files were removed. Folders already gone are fine. A file
    that cannot be removed (for example open in Word) stops everything with a retryable message; files
    removed before it stay removed, and the job is still in the app so the same action can be repeated."""
    removed = 0
    for folder in folders:
        if not folder.is_dir():
            continue
        count = sum(1 for p in folder.rglob("*") if p.is_file())
        try:
            _rmtree(folder)
        except OSError as exc:
            name = Path(getattr(exc, "filename", None) or folder).name
            raise IntakeError(
                f"Could not delete {name}: {exc.strerror or exc}. Close it if it is open (for example in Word) and try again. "
                "The job is still here, and any files already removed stay removed.",
                category="file_in_use", retryable=True,
            ) from exc
        removed += count
    return removed


def delete_job_application(settings: Settings, job_id: int, confirm_text: Optional[str] = None) -> dict:
    """Permanently delete a job and everything attached to it: its generated-document, outreach and
    contact rows and their files, and its follow-up reminders (they live on the job row). Web app only
    (never an MCP tool) and not undoable.

    One write lock is taken first and held to the end, so nothing can change the job between the check
    and the delete (marking it applied, a document being generated). Then the files go: if one cannot be
    removed the lock is released with the database untouched and the same call can be repeated. Only
    then are every row and the audit row written, in the same transaction. Ids are reused by SQLite, so
    leaving related rows or files behind would attach them to the next job that gets this id. An applied
    job needs its company name (or title) typed as `confirm_text`."""
    conn = _conn(settings)
    try:
        ensure_outreach_schema(conn)
        ensure_audit_table(conn)  # before the transaction: it commits whatever is pending
        conn.execute("BEGIN IMMEDIATE")
        try:
            job = get_job(conn, job_id)
            if job is None:
                raise JobNotFound(f"No job with id {job_id}")
            if job["applied_status"] == "applied":
                expected = _confirmation_text(job)
                if not _same_confirmation(confirm_text, expected):
                    raise IntakeError(
                        f"This job is marked applied. Type \"{expected}\" to confirm that you want to delete it for good.",
                        category="confirmation_required", retryable=False,
                    )
            document_paths = [r["path"] for r in conn.execute("SELECT path FROM generated_documents WHERE job_id = ?", (job_id,))]
            files_removed = _remove_job_files(_job_folders(settings, job, document_paths))
            for table in ("generated_documents", "outreach_messages", "contacts"):
                conn.execute(f"DELETE FROM {table} WHERE job_id = ?", (job_id,))
            conn.execute("DELETE FROM jobs WHERE id = ?", (job_id,))
            record_job_deletion(conn, job)
        except BaseException:
            conn.rollback()
            raise
        conn.commit()
        return {
            "deleted": True, "job_id": job_id, "company_name": job["company_name"],
            "job_title": job["job_title"], "files_removed": files_removed,
        }
    finally:
        conn.close()


def list_reminders(settings: Settings) -> list[dict]:
    """Applied jobs with a day 3/7/14 follow-up due. Reminders are dashboard items only."""
    from services import core

    out = []
    for job in core.list_applications(settings, due_only=True):
        out.append({"job_id": job["id"], "job_title": job["job_title"], "company_name": job["company_name"],
                    "applied_at": job["applied_at"], "milestone": job["due_milestone"]})
    return out


def complete_reminder(settings: Settings, job_id: int, milestone: int) -> dict:
    """Idempotent: completing a milestone that is no longer the due one changes nothing."""
    if milestone not in REMINDER_DAYS:
        raise IntakeError(f"Milestone must be one of {list(REMINDER_DAYS)}.", category="invalid_input", retryable=False)
    conn = connect_jobs(settings.jobs_db)
    try:
        job = get_job(conn, job_id)
        if job is None or not job["applied_at"]:
            raise LookupError(f"Job {job_id} has no application on record")
        due = due_milestone(job["applied_at"], job["reminder_3_sent_at"], job["reminder_7_sent_at"], job["reminder_14_sent_at"])
        if due is not None and milestone <= due:
            mark_reminders_sent_through(conn, job_id, milestone)
            return {"job_id": job_id, "completed": milestone, "changed": True}
        return {"job_id": job_id, "completed": milestone, "changed": False}
    finally:
        conn.close()


# --------------------------------------------------------------------------- roadmap

ROADMAP_STATUSES = ("pending", "in_progress", "done")


def set_milestone_status(settings: Settings, milestone_id: int, status: str) -> dict:
    if status not in ROADMAP_STATUSES:
        raise IntakeError(f"Status must be one of {list(ROADMAP_STATUSES)}.", category="invalid_input", retryable=False)
    conn = roadmap_db.connect(settings.roadmap_db)
    try:
        if roadmap_db.get_milestone(conn, milestone_id) is None:
            raise LookupError(f"No milestone with id {milestone_id}")
        roadmap_db.update_milestone_status(conn, milestone_id, status)
        return dict(roadmap_db.get_milestone(conn, milestone_id))
    finally:
        conn.close()
