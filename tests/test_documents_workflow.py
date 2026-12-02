"""Phase 5 tests: document generation + cache + history, outreach, tracking, reminders, roadmap.
Fake provider and temp databases only."""

from __future__ import annotations

import os
import sqlite3
import stat
from datetime import datetime, timedelta, timezone

import docx
import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from jobs.db import connect as connect_jobs, insert_job
from jobs.docx_tailor import Rewrite, TargetedEdits
from jobs.extract import JobExtraction
from jobs.outreach import OutreachDraft
from jobs.pdf_export import PdfConversionError
from jobs.tailor import CoverLetterOut
from llm_provider import LLMUnavailable
from llm_provider.base import StructuredResult
from resume.db import connect as connect_profile, insert_narrative, insert_profile
from resume.extract import ResumeProfile
from roadmap import db as roadmap_db
from services import documents as docs
from services.jobs import IntakeError
from services.settings import Settings


@pytest.fixture(autouse=True)
def fake_pdf(monkeypatch):
    """LibreOffice is slow and not always installed; stand in for it. Tests that need the failure path override this."""
    def convert(docx_path, *, timeout=60.0):
        pdf = docx_path.with_suffix(".pdf")
        pdf.write_bytes(b"%PDF-1.4 fake")
        return pdf
    monkeypatch.setattr(docs, "convert_docx_to_pdf", convert)


SUMMARY_INDEX = 2  # paragraph index of the summary in the fixture below
SUMMARY_TEXT = "Original summary line that is long enough to be offered to the model for rewording."


class FakeProvider:
    model = "fake-model:1"

    def __init__(self, note_len=100, fail=False):
        self.calls = 0
        self.note_len = note_len
        self.fail = fail

    def generate_structured(self, *, system, prompt, schema, prompt_version, max_tokens=None):
        self.calls += 1
        if self.fail:
            raise LLMUnavailable("Ollama is not running")
        if schema is CoverLetterOut:
            parsed = CoverLetterOut(cover_letter="Dear team,\n\nI am keen.\n\nThanks")
        elif schema is TargetedEdits:
            parsed = TargetedEdits(rewrites=[Rewrite(index=SUMMARY_INDEX, text="Tailored summary")], missing_skills=["Data modelling"])
        else:
            parsed = OutreachDraft(message="x" * self.note_len)
        return StructuredResult(parsed=parsed, provider="fake", model=self.model, prompt_version=prompt_version)

    def status(self):
        return {}


@pytest.fixture
def settings(tmp_path):
    s = Settings.for_directory(tmp_path)
    s.resume_dir.mkdir()
    d = docx.Document()
    d.add_paragraph("Kunal G")
    d.add_paragraph("SUMMARY")
    d.add_paragraph(SUMMARY_TEXT)
    d.save(s.resume_dir / "cv.docx")
    pc = connect_profile(s.profile_db)
    try:
        insert_profile(pc, "my resume text", ResumeProfile(seniority="senior", core_skills=["python"], domains=[], past_roles=[], summary="s"))
        insert_narrative(pc, "why AI, why UK")
    finally:
        pc.close()
    return s


@pytest.fixture
def job_id(settings):
    conn = connect_jobs(settings.jobs_db)
    try:
        return insert_job(conn, "Data Engineer posting", JobExtraction(job_title="Data Engineer", company_name="Acme Ltd", is_agency_posting=False))
    finally:
        conn.close()


def test_generate_creates_valid_drafts_and_history(settings, job_id):
    p = FakeProvider()
    out = docs.generate_documents(settings, job_id, provider=p)
    assert out["cached"] is False and p.calls == 2
    kinds = {d["kind"] for d in out["documents"]}
    assert kinds == {"resume_docx", "resume_pdf", "cover_letter_docx", "cover_letter_pdf"}  # PDFs replace the plain-text copy
    assert out["portfolio_gaps"] == ["Data modelling"] and "Nothing has been sent" in out["notice"]
    for d in out["documents"]:
        path = docs.document_file(settings, d["id"])
        assert path is not None and path.stat().st_size > 0
    resume = next(d for d in out["documents"] if d["kind"] == "resume_docx")
    text = [para.text for para in docx.Document(docs.document_file(settings, resume["id"])).paragraphs]
    assert text == ["Kunal G", "SUMMARY", "Tailored summary"]  # structure kept, only the rewritten paragraph changed


def test_repeat_generation_uses_cache_and_force_keeps_history(settings, job_id):
    p = FakeProvider()
    docs.generate_documents(settings, job_id, provider=p)
    again = docs.generate_documents(settings, job_id, provider=p)
    assert again["cached"] is True and p.calls == 2
    assert again["portfolio_gaps"] == ["Data modelling"]
    forced = docs.generate_documents(settings, job_id, provider=p, force=True)
    assert forced["cached"] is False and p.calls == 4
    assert len(docs.list_documents(settings, job_id)) == 8  # earlier versions are kept


def test_changed_resume_or_model_busts_the_cache(settings, job_id):
    p = FakeProvider()
    docs.generate_documents(settings, job_id, provider=p)
    pc = connect_profile(settings.profile_db)
    insert_profile(pc, "my UPDATED resume", ResumeProfile(seniority="s", core_skills=["python"], domains=[], past_roles=[], summary="s"))
    pc.close()
    assert docs.generate_documents(settings, job_id, provider=p)["cached"] is False
    other = FakeProvider()
    other.model = "other-model"
    assert docs.generate_documents(settings, job_id, provider=other)["cached"] is False


def test_tailoring_is_checked_against_the_resume_text_and_the_whole_posting(settings, monkeypatch):
    conn = connect_jobs(settings.jobs_db)
    try:
        jid = insert_job(conn, "Acme Ltd needs n8n experience. " + "x " * 2000, JobExtraction(job_title="Engineer", company_name="Acme Ltd", is_agency_posting=False))
    finally:
        conn.close()
    seen = {}

    def spy_select(paragraphs, posting_text=None):
        seen["selected_from"] = posting_text
        return []

    def spy_edits(candidates, job_block_text, **kwargs):
        seen.update(kwargs)
        return {}, [], []

    monkeypatch.setattr(docs, "select_rewrite_candidates", spy_select)
    monkeypatch.setattr(docs, "generate_targeted_edits", spy_edits)
    docs.generate_documents(settings, jid, provider=FakeProvider())
    # the evidence is the resume text plus the template's own text: the fixture's parsed profile lists
    # "python", which must not count
    assert seen["support_text"] == "my resume text\nKunal G\nSUMMARY\n" + SUMMARY_TEXT
    assert seen["posting_text"].startswith("Acme Ltd needs n8n") and seen["selected_from"] == seen["posting_text"]


class _ClaimingProvider(FakeProvider):
    """Rewrites the summary to claim a tool the resume never mentions."""

    def generate_structured(self, *, system, prompt, schema, prompt_version, max_tokens=None):
        if schema is TargetedEdits:
            self.calls += 1
            parsed = TargetedEdits(rewrites=[Rewrite(index=SUMMARY_INDEX, text="Tailored summary using n8n")], missing_skills=[])
            return StructuredResult(parsed=parsed, provider="fake", model=self.model, prompt_version=prompt_version)
        return super().generate_structured(system=system, prompt=prompt, schema=schema, prompt_version=prompt_version, max_tokens=max_tokens)


def test_a_rewrite_claiming_a_skill_the_resume_lacks_never_reaches_the_document(settings, job_id):
    out = docs.generate_documents(settings, job_id, provider=_ClaimingProvider())
    resume = next(d for d in out["documents"] if d["kind"] == "resume_docx")
    text = [para.text for para in docx.Document(docs.document_file(settings, resume["id"])).paragraphs]
    assert text == ["Kunal G", "SUMMARY", SUMMARY_TEXT]  # the original wording was kept
    assert any("n8n" in w and "does not show" in w for w in out["warnings"])


def test_the_cache_key_follows_the_resume_rewrite_prompt_version(monkeypatch):
    kwargs = dict(resume_text="r", template_sha="t", job_text="j", company="c", model="m")
    before = docs.compute_input_hash(**kwargs)
    monkeypatch.setattr(docs, "DOCX_PROMPT_VERSION", "docx-edits-next")
    assert docs.compute_input_hash(**kwargs) != before  # old cached documents are not reused after a prompt change


def test_the_stored_document_version_names_the_guard_that_produced_it(settings, job_id):
    out = docs.generate_documents(settings, job_id, provider=FakeProvider())
    conn = connect_jobs(settings.jobs_db)
    try:
        versions = {r[0] for r in conn.execute("SELECT prompt_version FROM generated_documents")}
    finally:
        conn.close()
    assert versions and all(v.endswith("+" + docs.GROUNDING_VERSION) for v in versions)


def test_the_cache_key_follows_the_grounding_vocabulary(monkeypatch):
    kwargs = dict(resume_text="r", template_sha="t", job_text="j", company="c", model="m")
    before = docs.compute_input_hash(**kwargs)
    assert docs.compute_input_hash(**kwargs) == before
    monkeypatch.setattr(docs, "GROUNDING_VERSION", "a-changed-vocabulary")
    assert docs.compute_input_hash(**kwargs) != before  # a document made under an older guard is not reused


def test_missing_template_still_produces_text_and_cover_letter_with_warning(settings, job_id):
    (settings.resume_dir / "cv.docx").unlink()
    out = docs.generate_documents(settings, job_id, provider=FakeProvider())
    assert {d["kind"] for d in out["documents"]} == {"resume_pdf", "cover_letter_docx", "cover_letter_pdf"}
    assert any("No base resume" in w for w in out["warnings"])


def test_pdf_failure_keeps_word_files_and_falls_back_to_plain_text(settings, job_id, monkeypatch):
    def broken(docx_path, *, timeout=60.0):
        raise PdfConversionError("LibreOffice ('soffice') not found")
    monkeypatch.setattr(docs, "convert_docx_to_pdf", broken)
    out = docs.generate_documents(settings, job_id, provider=FakeProvider())
    assert {d["kind"] for d in out["documents"]} == {"resume_docx", "cover_letter_docx", "resume_ats_txt"}
    assert any("Could not make a PDF" in w for w in out["warnings"])


def test_pdf_download_is_served_as_a_pdf(settings, job_id):
    out = docs.generate_documents(settings, job_id, provider=FakeProvider())
    pdf = next(d for d in out["documents"] if d["kind"] == "resume_pdf")
    client = TestClient(create_app(settings))
    r = client.get(f"/api/documents/{pdf['id']}/download")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")


def test_no_resume_on_file_is_a_clear_non_retryable_error(tmp_path):
    s = Settings.for_directory(tmp_path)
    conn = connect_jobs(s.jobs_db)
    jid = insert_job(conn, "x", JobExtraction(job_title="T", is_agency_posting=False))
    conn.close()
    with pytest.raises(IntakeError) as err:
        docs.generate_documents(s, jid, provider=FakeProvider())
    assert err.value.category == "missing_profile" and not err.value.retryable


def test_model_down_is_retryable_and_leaves_no_documents(settings, job_id):
    with pytest.raises(IntakeError) as err:
        docs.generate_documents(settings, job_id, provider=FakeProvider(fail=True))
    assert err.value.retryable
    assert docs.list_documents(settings, job_id) == []


def test_unknown_job_raises_lookup_error(settings):
    with pytest.raises(LookupError):
        docs.generate_documents(settings, 999, provider=FakeProvider())


def test_download_refuses_paths_outside_the_output_directory(settings, job_id, tmp_path):
    outside = tmp_path / "secret.txt"
    outside.write_text("x")
    conn = connect_jobs(settings.jobs_db)
    conn.executescript(docs._SCHEMA)
    conn.execute("INSERT INTO generated_documents (job_id,kind,input_hash,model,prompt_version,path,created_at) VALUES (?,?,?,?,?,?,?)",
                 (job_id, "resume_ats_txt", "h", "m", "v", str(outside), "now"))
    conn.commit()
    doc_id = conn.execute("SELECT id FROM generated_documents").fetchone()[0]
    conn.close()
    assert docs.document_file(settings, doc_id) is None


# ---- outreach


def test_linkedin_note_over_limit_is_rejected_not_truncated_or_saved(settings, job_id):
    with pytest.raises(IntakeError) as err:
        docs.draft_outreach(settings, job_id, channel="linkedin_note", contact_name="Sam", provider=FakeProvider(note_len=400))
    assert err.value.category == "length_exceeded"
    assert docs.list_outreach(settings, job_id) == []


def test_outreach_draft_is_saved_for_review_and_listed(settings, job_id):
    out = docs.draft_outreach(settings, job_id, channel="linkedin_note", contact_name="Sam", contact_title="Recruiter", provider=FakeProvider(note_len=120))
    assert out["char_count"] == 120 and "Nothing has been sent" in out["notice"]
    listed = docs.list_outreach(settings, job_id)
    assert listed[0]["message"] == "x" * 120 and listed[0]["contact_name"] == "Sam"


def test_outreach_needs_narrative_and_valid_channel(tmp_path):
    s = Settings.for_directory(tmp_path)
    conn = connect_jobs(s.jobs_db)
    jid = insert_job(conn, "x", JobExtraction(job_title="T", is_agency_posting=False))
    conn.close()
    with pytest.raises(IntakeError):
        docs.draft_outreach(s, jid, channel="email", contact_name="Sam", provider=FakeProvider())
    with pytest.raises(IntakeError):
        docs.draft_outreach(s, jid, channel="sms", contact_name="Sam", provider=FakeProvider())


# ---- tracking and reminders


def _apply_days_ago(settings, job_id, days):
    docs.set_application_status(settings, job_id, "applied")
    conn = connect_jobs(settings.jobs_db)
    conn.execute("UPDATE jobs SET applied_at=? WHERE id=?", ((datetime.now(timezone.utc) - timedelta(days=days)).isoformat(), job_id))
    conn.commit()
    conn.close()


def test_applied_records_stage_and_discard_replaces_it(settings, job_id):
    docs.set_application_status(settings, job_id, "applied")
    conn = connect_jobs(settings.jobs_db)
    assert conn.execute("SELECT workflow_stage, applied_status FROM jobs").fetchone()[:] == ("APPLIED", "applied")
    conn.close()
    docs.set_application_status(settings, job_id, "discarded")
    conn = connect_jobs(settings.jobs_db)
    assert conn.execute("SELECT workflow_stage FROM jobs").fetchone()[0] == "DISCARDED"
    conn.close()


def _row(settings, job_id):
    conn = connect_jobs(settings.jobs_db)
    try:
        return dict(conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone())
    finally:
        conn.close()


def test_undo_takes_back_applied_and_removes_its_reminders(settings, job_id):
    _apply_days_ago(settings, job_id, 4)
    assert docs.list_reminders(settings)  # day 3 follow-up is due
    out = docs.set_application_status(settings, job_id, "undo")
    row = _row(settings, job_id)
    assert out["applied_status"] is None and row["applied_status"] is None and row["applied_at"] is None
    assert docs.list_reminders(settings) == []
    assert row["workflow_stage"] != "APPLIED"


def test_undo_takes_back_a_discard(settings, job_id):
    docs.set_application_status(settings, job_id, "discarded")
    docs.set_application_status(settings, job_id, "undo")
    row = _row(settings, job_id)
    assert row["applied_status"] is None and row["workflow_stage"] != "DISCARDED"


def test_undo_restores_documents_stage_when_documents_exist(settings, job_id):
    docs.generate_documents(settings, job_id, provider=FakeProvider())
    docs.set_application_status(settings, job_id, "applied")
    docs.set_application_status(settings, job_id, "undo")
    assert _row(settings, job_id)["workflow_stage"] == "DOCUMENTS_GENERATED"


def test_undo_is_audited_and_unknown_job_is_rejected(settings, job_id):
    docs.set_application_status(settings, job_id, "applied")
    docs.set_application_status(settings, job_id, "undo")
    conn = connect_jobs(settings.jobs_db)
    try:
        rows = conn.execute("SELECT action, previous_status, result FROM mcp_audit_log ORDER BY id").fetchall()
    finally:
        conn.close()
    assert [tuple(r) for r in rows] == [("applied", None, "success"), ("undo", "applied", "success")]
    with pytest.raises(ValueError):
        docs.set_application_status(settings, 9999, "undo")


def test_undo_on_an_undecided_job_is_rejected_audited_and_leaves_the_stage(settings, job_id):
    from mcp_server.tools import NothingToUndo

    before = _row(settings, job_id)["workflow_stage"]
    with pytest.raises(NothingToUndo):
        docs.set_application_status(settings, job_id, "undo")
    assert _row(settings, job_id)["workflow_stage"] == before
    conn = connect_jobs(settings.jobs_db)
    try:
        rows = conn.execute("SELECT action, previous_status, result FROM mcp_audit_log").fetchall()
    finally:
        conn.close()
    assert [tuple(r) for r in rows] == [("undo", None, "error")]
    client = TestClient(create_app(settings))
    assert client.post(f"/api/applications/{job_id}/action", json={"action": "undo"}).status_code == 409


def test_undo_is_not_an_mcp_action(settings, job_id):
    from mcp_server import tools

    with pytest.raises(ValueError):
        tools.track_application(job_id, "undo", jobs_db=str(settings.jobs_db))


def test_api_accepts_undo(settings, job_id):
    client = TestClient(create_app(settings))
    assert client.post(f"/api/applications/{job_id}/action", json={"action": "applied"}).status_code == 200
    res = client.post(f"/api/applications/{job_id}/action", json={"action": "undo"})
    assert res.status_code == 200 and res.json()["applied_status"] is None


def test_reminders_surface_at_day_3_7_14_and_are_not_duplicated(settings, job_id):
    docs.set_application_status(settings, job_id, "applied")
    assert docs.list_reminders(settings) == []  # day 0
    _apply_days_ago(settings, job_id, 3)
    assert docs.list_reminders(settings)[0]["milestone"] == 3
    assert docs.complete_reminder(settings, job_id, 3)["changed"] is True
    assert docs.list_reminders(settings) == []
    assert docs.complete_reminder(settings, job_id, 3)["changed"] is False  # running twice changes nothing
    _apply_days_ago(settings, job_id, 8)
    assert docs.list_reminders(settings)[0]["milestone"] == 7


def test_reminder_milestone_must_be_valid_and_job_applied(settings, job_id):
    with pytest.raises(IntakeError):
        docs.complete_reminder(settings, job_id, 5)
    with pytest.raises(LookupError):
        docs.complete_reminder(settings, job_id, 3)  # never applied


# ---- roadmap


def test_milestone_status_update_and_validation(settings):
    conn = roadmap_db.connect(settings.roadmap_db)
    mid = roadmap_db.insert_milestone(conn, "Dec", "Practice DSA", 1)
    conn.close()
    assert docs.set_milestone_status(settings, mid, "done")["status"] == "done"
    with pytest.raises(IntakeError):
        docs.set_milestone_status(settings, mid, "finished")
    with pytest.raises(LookupError):
        docs.set_milestone_status(settings, 999, "done")


# ---- API


def test_api_documents_download_and_actions(settings, job_id, monkeypatch):
    client = TestClient(create_app(settings))
    monkeypatch.setattr(docs, "get_provider", lambda *a, **k: FakeProvider())
    res = client.post(f"/api/jobs/{job_id}/documents", json={}).json()
    assert res["cached"] is False
    again = client.post(f"/api/jobs/{job_id}/documents", json={}).json()
    assert again["cached"] is True
    doc = res["documents"][0]
    dl = client.get(f"/api/documents/{doc['id']}/download")
    assert dl.status_code == 200 and len(dl.content) > 0
    assert client.get("/api/documents/9999/download").status_code == 404
    assert len(client.get(f"/api/jobs/{job_id}/documents").json()) == 4
    assert client.post("/api/jobs/999/documents", json={}).status_code == 404
    assert client.post(f"/api/applications/{job_id}/action", json={"action": "applied"}).json()["applied_status"] == "applied"
    assert client.post("/api/applications/999/action", json={"action": "applied"}).status_code == 404
    assert client.post(f"/api/applications/{job_id}/reminders/complete", json={"milestone": 5}).status_code == 422
    assert client.get("/api/reminders").json() == []
    assert client.post(f"/api/jobs/{job_id}/outreach", json={"channel": "email", "contact_name": ""}).status_code == 422
    assert client.post("/api/roadmap/milestones/1", json={"status": "bogus"}).status_code == 422


def test_outreach_retries_with_the_overage_in_the_prompt_then_succeeds(settings, job_id):
    class Shrinking(FakeProvider):
        def generate_structured(self, **kw):
            self.note_len = 400 if self.calls == 0 else 120
            if self.calls == 1:
                assert "previous draft was 400 characters" in kw["prompt"]
            return super().generate_structured(**kw)

    out = docs.draft_outreach(settings, job_id, channel="linkedin_note", contact_name="Sam", provider=Shrinking())
    assert out["char_count"] == 120


# ---- deleting a job (web app only; see spec-delete-job-application)


def _rows(settings, table, job_id):
    conn = connect_jobs(settings.jobs_db)
    try:
        return conn.execute(f"SELECT * FROM {table} WHERE job_id = ?", (job_id,)).fetchall()
    finally:
        conn.close()


def _job_exists(settings, job_id) -> bool:
    conn = connect_jobs(settings.jobs_db)
    try:
        return conn.execute("SELECT 1 FROM jobs WHERE id = ?", (job_id,)).fetchone() is not None
    finally:
        conn.close()


def _audit(settings):
    conn = connect_jobs(settings.jobs_db)
    try:
        return conn.execute("SELECT * FROM mcp_audit_log WHERE action = 'delete' ORDER BY id").fetchall()
    finally:
        conn.close()


def _files_under(root):
    return sorted(p for p in root.rglob("*") if p.is_file()) if root.exists() else []


@pytest.fixture
def full_job(settings, job_id):
    """A job with generated documents, a contact and an outreach draft, so a delete has everything to clean."""
    docs.generate_documents(settings, job_id, provider=FakeProvider())
    docs.draft_outreach(settings, job_id, channel="email", contact_name="Sam", provider=FakeProvider(note_len=120))
    return job_id


def test_delete_removes_the_job_its_rows_its_files_and_writes_one_audit_row(settings, full_job):
    assert _rows(settings, "generated_documents", full_job) and _rows(settings, "contacts", full_job)
    assert _rows(settings, "outreach_messages", full_job) and _files_under(settings.generated_dir)

    out = docs.delete_job_application(settings, full_job)

    assert out["deleted"] is True and out["job_id"] == full_job and out["company_name"] == "Acme Ltd"
    assert out["files_removed"] >= 5  # resume and cover letter in two formats, the posting copy, details, the draft
    assert not _job_exists(settings, full_job)
    for table in ("generated_documents", "contacts", "outreach_messages"):
        assert _rows(settings, table, full_job) == []
    assert _files_under(settings.generated_dir) == []
    rows = _audit(settings)
    assert len(rows) == 1
    row = rows[0]
    assert (row["job_id"], row["company_name"], row["job_title"], row["result"]) == (full_job, "Acme Ltd", "Data Engineer", "success")
    assert row["previous_status"] is None and row["applied_at"] is None


def test_the_audit_row_holds_no_posting_or_document_text(settings, full_job):
    docs.delete_job_application(settings, full_job)
    text = " ".join(str(v) for v in dict(_audit(settings)[0]).values())
    assert "Data Engineer posting" not in text and "Tailored summary" not in text and "I am keen" not in text


def test_a_discarded_job_is_deleted_without_typed_confirmation(settings, full_job):
    docs.set_application_status(settings, full_job, "discarded")
    assert docs.delete_job_application(settings, full_job)["deleted"] is True
    assert _audit(settings)[0]["previous_status"] == "discarded"


def test_an_applied_job_needs_its_company_typed_and_nothing_changes_until_then(settings, full_job):
    docs.set_application_status(settings, full_job, "applied")
    before = _files_under(settings.generated_dir)
    for attempt in (None, "", "  ", "Acme", "Some Other Ltd"):
        with pytest.raises(IntakeError) as caught:
            docs.delete_job_application(settings, full_job, attempt)
        assert caught.value.category == "confirmation_required" and "Acme Ltd" in str(caught.value) and not caught.value.retryable
    assert _job_exists(settings, full_job) and _files_under(settings.generated_dir) == before
    assert _rows(settings, "generated_documents", full_job) and _audit(settings) == []

    out = docs.delete_job_application(settings, full_job, "  acme LTD ")  # trimmed and case-insensitive
    assert out["deleted"] is True and not _job_exists(settings, full_job)
    row = _audit(settings)[0]
    assert row["previous_status"] == "applied" and row["applied_at"] is not None


def test_an_applied_job_with_no_company_is_confirmed_by_its_title(settings):
    conn = connect_jobs(settings.jobs_db)
    jid = insert_job(conn, "posting", JobExtraction(job_title="Platform Engineer", is_agency_posting=False))
    conn.close()
    docs.set_application_status(settings, jid, "applied")
    with pytest.raises(IntakeError, match="Platform Engineer"):
        docs.delete_job_application(settings, jid, "anything")
    assert docs.delete_job_application(settings, jid, "platform engineer")["deleted"] is True


def test_deleting_an_unknown_job_is_a_lookup_error(settings):
    with pytest.raises(LookupError):
        docs.delete_job_application(settings, 999)
    assert _audit(settings) == []


def test_a_file_that_cannot_be_removed_stops_the_delete_and_a_retry_completes_it(settings, full_job, monkeypatch):
    real_rmtree = docs.shutil.rmtree

    def locked(path, *a, **kw):
        raise PermissionError(13, "The process cannot access the file because it is being used by another process", str(path) + "\\resume.docx")

    monkeypatch.setattr(docs.shutil, "rmtree", locked)
    with pytest.raises(IntakeError) as caught:
        docs.delete_job_application(settings, full_job)
    assert caught.value.category == "file_in_use" and caught.value.retryable and "resume.docx" in str(caught.value)
    assert _job_exists(settings, full_job) and _rows(settings, "generated_documents", full_job) and _audit(settings) == []

    monkeypatch.setattr(docs.shutil, "rmtree", real_rmtree)
    assert docs.delete_job_application(settings, full_job)["deleted"] is True
    assert not _job_exists(settings, full_job) and _files_under(settings.generated_dir) == []


def test_files_that_are_already_gone_do_not_block_the_delete(settings, full_job):
    for path in _files_under(settings.generated_dir):
        path.unlink()
    out = docs.delete_job_application(settings, full_job)
    assert out["deleted"] is True and out["files_removed"] == 0 and not _job_exists(settings, full_job)


def test_a_stored_path_outside_the_output_folder_is_never_touched(settings, full_job, tmp_path):
    outside = tmp_path / "elsewhere" / "precious.docx"
    outside.parent.mkdir()
    outside.write_text("keep me")
    conn = connect_jobs(settings.jobs_db)
    conn.execute("UPDATE generated_documents SET path = ? WHERE job_id = ?", (str(outside), full_job))
    conn.commit()
    conn.close()
    docs.delete_job_application(settings, full_job)
    assert outside.read_text() == "keep me" and _rows(settings, "generated_documents", full_job) == []


def test_another_jobs_documents_and_folder_are_left_alone(settings, full_job):
    conn = connect_jobs(settings.jobs_db)
    other = insert_job(conn, "Other posting", JobExtraction(job_title="ML Engineer", company_name="Beta Ltd", is_agency_posting=False))
    conn.close()
    docs.generate_documents(settings, other, provider=FakeProvider())
    keep = _files_under(settings.generated_dir / f"beta-ltd-ml-engineer-job{other}")
    assert keep

    docs.delete_job_application(settings, full_job)

    assert _job_exists(settings, other) and _rows(settings, "generated_documents", other)
    assert _files_under(settings.generated_dir / f"beta-ltd-ml-engineer-job{other}") == keep


def test_a_job_that_reuses_the_deleted_ones_id_starts_clean(settings, full_job):
    docs.delete_job_application(settings, full_job)
    conn = connect_jobs(settings.jobs_db)
    reused = insert_job(conn, "New posting", JobExtraction(job_title="Data Engineer", company_name="Acme Ltd", is_agency_posting=False))
    conn.close()
    assert reused == full_job  # SQLite hands the id out again: nothing may be waiting for it
    assert docs.list_documents(settings, reused) == [] and docs.list_outreach(settings, reused) == []
    assert _files_under(settings.generated_dir) == []


def test_a_read_only_file_does_not_block_the_delete(settings, full_job):
    target = next(p for p in _files_under(settings.generated_dir) if p.suffix == ".docx")
    os.chmod(target, stat.S_IREAD)  # Windows refuses to delete this although nothing has it open
    assert docs.delete_job_application(settings, full_job)["deleted"] is True
    assert _files_under(settings.generated_dir) == []


def test_a_folder_left_under_an_old_company_name_is_removed_too(settings, full_job):
    stale = settings.generated_dir / f"oldco-oldrole-job{full_job}" / "abc123" / "resume.docx"
    stale.parent.mkdir(parents=True)
    stale.write_text("left behind by a run that changed the company")
    neighbour = settings.generated_dir / f"oldco-oldrole-job{full_job}1" / "x.docx"  # job 11 is another job
    neighbour.parent.mkdir(parents=True)
    neighbour.write_text("job 11's")
    docs.delete_job_application(settings, full_job)
    assert not stale.exists() and neighbour.read_text() == "job 11's"


def test_a_stored_path_to_another_jobs_file_inside_the_output_folder_is_never_touched(settings, full_job):
    other = settings.generated_dir / "other-co-other-role-job99" / "h" / "resume.docx"
    other.parent.mkdir(parents=True)
    other.write_text("job 99's resume")
    at_root = settings.generated_dir / "stray.docx"
    at_root.write_text("a stray file at the root")
    conn = connect_jobs(settings.jobs_db)
    conn.execute("UPDATE generated_documents SET path = ? WHERE job_id = ? AND kind = 'resume_docx'", (str(other), full_job))
    conn.execute("UPDATE generated_documents SET path = ? WHERE job_id = ? AND kind = 'resume_pdf'", (str(at_root), full_job))
    conn.commit()
    conn.close()
    docs.delete_job_application(settings, full_job)
    assert other.read_text() == "job 99's resume" and at_root.read_text() == "a stray file at the root"
    assert not _job_exists(settings, full_job)


def test_an_applied_job_with_no_company_and_no_title_is_confirmed_by_its_id(settings):
    conn = connect_jobs(settings.jobs_db)
    jid = insert_job(conn, "posting", JobExtraction(job_title=" ", is_agency_posting=False))
    conn.close()
    docs.set_application_status(settings, jid, "applied")
    for attempt in (None, "", "   "):
        with pytest.raises(IntakeError, match=f"job {jid}"):
            docs.delete_job_application(settings, jid, attempt)
    assert docs.delete_job_application(settings, jid, f"Job {jid}")["deleted"] is True


def test_the_typed_confirmation_ignores_spacing_case_and_accent_form(settings):
    conn = connect_jobs(settings.jobs_db)
    jid = insert_job(conn, "posting", JobExtraction(job_title="Engineer", company_name="Caf\u00e9\u00a0 Ltd", is_agency_posting=False))
    conn.close()
    docs.set_application_status(settings, jid, "applied")
    with pytest.raises(IntakeError):
        docs.delete_job_application(settings, jid, "Cafe Ltd")  # a different name stays different
    # the browser shows one space; the stored name has a non-breaking space and a space; accents may be typed decomposed
    assert docs.delete_job_application(settings, jid, "  cafe\u0301 LTD ")["deleted"] is True


def test_the_delete_holds_the_write_lock_so_nothing_can_slip_in_before_the_files_go(settings, full_job, monkeypatch):
    seen = {}
    real = docs._remove_job_files

    def probe(folders):
        other = sqlite3.connect(settings.jobs_db, timeout=0)
        try:
            other.execute("UPDATE jobs SET applied_status = 'applied' WHERE id = ?", (full_job,))
            seen["blocked"] = False
        except sqlite3.OperationalError as exc:
            seen["blocked"] = "locked" in str(exc)
        finally:
            other.close()
        return real(folders)

    monkeypatch.setattr(docs, "_remove_job_files", probe)
    docs.delete_job_application(settings, full_job)
    assert seen == {"blocked": True}


def test_a_failed_file_removal_releases_the_lock_and_leaves_the_job_usable(settings, full_job, monkeypatch):
    def locked(path, *a, **kw):
        raise PermissionError(13, "in use", str(path) + "\\resume.docx")

    monkeypatch.setattr(docs.shutil, "rmtree", locked)
    with pytest.raises(IntakeError, match="The job is still here"):
        docs.delete_job_application(settings, full_job)
    docs.set_application_status(settings, full_job, "discarded")  # a writer is not stuck behind a dead lock
    assert _job_exists(settings, full_job) and _audit(settings) == []


def test_generation_that_finishes_after_the_job_was_deleted_writes_nothing(settings, job_id):
    class DeletesWhileWorking(FakeProvider):
        def generate_structured(self, **kw):
            if self.calls == 0:
                docs.delete_job_application(settings, job_id)  # the user deletes the job during the long model call
            return super().generate_structured(**kw)

    with pytest.raises(docs.JobNotFound):
        docs.generate_documents(settings, job_id, provider=DeletesWhileWorking())
    assert not _job_exists(settings, job_id)
    assert _rows(settings, "generated_documents", job_id) == [] and _files_under(settings.generated_dir) == []


def test_every_table_keyed_by_job_id_is_cleaned_by_a_delete(settings, job_id):
    # A new table with a job_id column must be added to delete_job_application (SQLite reuses ids), or here on purpose.
    docs.draft_outreach(settings, job_id, channel="email", contact_name="Sam", provider=FakeProvider(note_len=50))
    conn = connect_jobs(settings.jobs_db)
    try:
        tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        keyed = {t for t in tables if "job_id" in [c[1] for c in conn.execute(f"PRAGMA table_info({t})")]}
    finally:
        conn.close()
    # the audit table also has a job_id (created on first use); its rows stay on purpose, as the record of the delete
    assert keyed - {"mcp_audit_log"} == {"generated_documents", "outreach_messages", "contacts"}
