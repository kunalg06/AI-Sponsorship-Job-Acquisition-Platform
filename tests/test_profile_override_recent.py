"""Profile upload (local-model extraction, replace-until-changed), per-job sponsor override,
recently-applied view with tailored files, and the fast tailoring helpers. Fakes only."""

from __future__ import annotations

import base64
import io
from datetime import datetime, timedelta, timezone

import docx
import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from jobs.db import connect as connect_jobs, insert_job
from jobs.docx_tailor import (
    Rewrite,
    SourceParagraph,
    TargetedEdits,
    extract_paragraphs,
    generate_targeted_edits,
    select_rewrite_candidates,
)
from jobs.extract import JobExtraction
from llm_provider import LLMUnavailable
from llm_provider.base import StructuredResult
from resume.db import connect as connect_profile, get_latest_profile
from resume.extract import ResumeProfile
from services import documents as docs, jobs as svc, profile as profile_svc
from services.settings import Settings


class ProfileProvider:
    model = "fake"

    def __init__(self, skills=("python", "sql"), fail=False):
        self.skills, self.fail, self.calls = list(skills), fail, 0

    def generate_structured(self, *, system, prompt, schema, prompt_version, max_tokens=None):
        self.calls += 1
        if self.fail:
            raise LLMUnavailable("Ollama is not running")
        parsed = ResumeProfile(full_name="Test Person", seniority="mid", core_skills=self.skills, domains=["ml"], past_roles=["Engineer"], summary="A summary.")
        return StructuredResult(parsed=parsed, provider="fake", model="fake", prompt_version=prompt_version)


def _docx_bytes(text="Python engineer. " * 20) -> bytes:
    d = docx.Document()
    d.add_paragraph(text)
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


@pytest.fixture
def settings(tmp_path):
    return Settings.for_directory(tmp_path)


# --------------------------------------------------------------------------- profile


def test_upload_extracts_with_the_local_provider_and_keeps_the_docx_as_template(settings):
    out = profile_svc.save_resume(settings, "My CV.docx", _docx_bytes(), provider=ProfileProvider())
    assert out["has_resume"] and out["profile"]["core_skills"] == ["python", "sql"]
    assert out["file"]["name"] == "My CV.docx" and out["file"]["has_word_template"] is True
    assert (settings.resume_dir / "My CV.docx").is_file()


def test_a_new_upload_replaces_the_cv_and_archives_the_old_file(settings):
    profile_svc.save_resume(settings, "old.docx", _docx_bytes("Old CV text. " * 30), provider=ProfileProvider())
    profile_svc.save_resume(settings, "new.docx", _docx_bytes("New CV text. " * 30), provider=ProfileProvider(skills=["rust"]))
    assert [p.name for p in settings.resume_dir.glob("*.docx")] == ["new.docx"]
    assert any(p.name.endswith("old.docx") for p in (settings.resume_dir / "previous").iterdir())
    conn = connect_profile(settings.profile_db)
    try:
        assert get_latest_profile(conn).core_skills == ["rust"]
    finally:
        conn.close()


def test_model_failure_leaves_the_existing_cv_untouched(settings):
    profile_svc.save_resume(settings, "keep.docx", _docx_bytes(), provider=ProfileProvider())
    with pytest.raises(svc.IntakeError) as exc:
        profile_svc.save_resume(settings, "new.docx", _docx_bytes("Other. " * 40), provider=ProfileProvider(fail=True))
    assert exc.value.category == "llm_unavailable" and exc.value.retryable
    assert (settings.resume_dir / "keep.docx").is_file() and not (settings.resume_dir / "new.docx").exists()
    assert profile_svc.get_profile(settings)["profile"]["core_skills"] == ["python", "sql"]


def test_no_skills_found_is_not_saved(settings):
    with pytest.raises(svc.IntakeError):
        profile_svc.save_resume(settings, "cv.docx", _docx_bytes(), provider=ProfileProvider(skills=[]))
    assert profile_svc.get_profile(settings)["has_resume"] is False


@pytest.mark.parametrize(
    "name,content",
    [("cv.pdf", b"%PDF-1.4 " * 50), ("cv.docx", b"not a zip " * 40), ("cv.txt", b"short"), ("cv.docx", b"")],
)
def test_bad_uploads_are_rejected_with_a_clear_error(settings, name, content):
    with pytest.raises(svc.IntakeError) as exc:
        profile_svc.save_resume(settings, name, content, provider=ProfileProvider())
    assert exc.value.category == "invalid_input" and not exc.value.retryable


def test_text_upload_works_but_says_no_formatted_template(settings):
    out = profile_svc.save_resume(settings, "cv.txt", ("Python developer " * 30).encode(), provider=ProfileProvider())
    assert out["file"]["has_word_template"] is False and "Upload a .docx" in out["note"]


def test_upload_filename_cannot_escape_the_resume_folder(settings):
    profile_svc.save_resume(settings, "../../evil.docx", _docx_bytes(), provider=ProfileProvider())
    assert (settings.resume_dir / "evil.docx").is_file()
    assert not (settings.resume_dir.parent.parent / "evil.docx").exists()


def test_profile_api_round_trip(settings, monkeypatch):
    import services.profile as module

    real = module.extract_profile
    monkeypatch.setattr(module, "extract_profile", lambda text, provider=None: real(text, provider=ProfileProvider()))
    client = TestClient(create_app(settings))
    assert client.get("/api/profile").json()["has_resume"] is False
    body = {"filename": "cv.docx", "content_base64": base64.b64encode(_docx_bytes()).decode()}
    assert client.post("/api/profile/resume", json=body).json()["profile"]["full_name"] == "Test Person"
    assert client.post("/api/profile/resume", json={"filename": "cv.docx", "content_base64": "!!!"}).status_code == 422


# --------------------------------------------------------------------------- sponsor override


def _job(settings, **kw):
    conn = connect_jobs(settings.jobs_db)
    try:
        return insert_job(conn, "Engineer posting " * 5, JobExtraction(job_title="Engineer", company_name="Acme", is_agency_posting=False, **kw))
    finally:
        conn.close()


def test_override_is_recorded_separately_and_survives_a_rerun(settings):
    job_id = _job(settings)
    assert svc.job_detail(settings, job_id)["sponsor_override"] is None
    out = svc.set_sponsor_override(settings, job_id, "not_applicable", "Role is in Germany")
    assert out["sponsor_override"]["kind"] == "not_applicable" and out["sponsor_override"]["note"] == "Role is in Germany"
    rerun = svc.run_pipeline(settings, job_id, skip_match=True)
    assert rerun["sponsor_override"]["kind"] == "not_applicable"  # a re-run never overwrites the user's decision
    assert rerun["sponsor"]["status"]  # the register verdict is still reported on its own


def test_override_records_a_utc_timestamp_and_clearing_removes_it(settings):
    """SPEC FR-04: a user override carries an audit record and timestamp."""
    before = datetime.now(timezone.utc)
    job_id = _job(settings)
    out = svc.set_sponsor_override(settings, job_id, "confirmed", "HR email")
    at = datetime.fromisoformat(out["sponsor_override"]["at"])
    assert at.tzinfo is not None and at.utcoffset() == timedelta(0)  # stored as UTC
    assert before - timedelta(seconds=2) <= at <= datetime.now(timezone.utc) + timedelta(seconds=2)
    assert svc.job_detail(settings, job_id)["sponsor_override"]["at"] == out["sponsor_override"]["at"]  # it persists
    assert svc.set_sponsor_override(settings, job_id, "clear")["sponsor_override"] is None


def test_override_removes_the_cannot_verify_review_item_and_can_be_cleared(settings):
    job_id = _job(settings)
    svc.run_pipeline(settings, job_id, skip_match=True)
    assert any("override" in u for u in svc.job_detail(settings, job_id)["unresolved"])
    after = svc.set_sponsor_override(settings, job_id, "confirmed")
    assert not any("Sponsor status cannot be verified" in u for u in after["unresolved"])
    assert svc.set_sponsor_override(settings, job_id, "clear")["sponsor_override"] is None


def test_override_rejects_unknown_kind_and_unknown_job(settings):
    job_id = _job(settings)
    with pytest.raises(svc.IntakeError):
        svc.set_sponsor_override(settings, job_id, "whatever")
    with pytest.raises(LookupError):
        svc.set_sponsor_override(settings, 999, "confirmed")
    client = TestClient(create_app(settings))
    assert client.post("/api/jobs/999/sponsor-override", json={"kind": "confirmed"}).status_code == 404
    assert client.post(f"/api/jobs/{job_id}/sponsor-override", json={"kind": "bad"}).status_code == 422
    assert client.post(f"/api/jobs/{job_id}/sponsor-override", json={"kind": "confirmed", "note": "x"}).status_code == 200


# --------------------------------------------------------------------------- salary


def test_salary_is_only_what_the_posting_states(settings):
    stated = _job(settings, salary_raw="$120k - $140k")
    blank = _job(settings)
    assert svc.run_pipeline(settings, stated, skip_match=True)["salary"] == {"text": "$120k - $140k"}
    assert svc.run_pipeline(settings, blank, skip_match=True)["salary"] == {"text": None}
    assert not any("alary" in u for u in svc.job_detail(settings, blank)["unresolved"])


# --------------------------------------------------------------------------- recently applied


def test_recent_applications_lists_applied_jobs_with_their_tailored_files(settings, tmp_path):
    settings.resume_dir.mkdir()
    d = docx.Document()
    d.add_paragraph("Name")
    d.save(settings.resume_dir / "cv.docx")
    pc = connect_profile(settings.profile_db)
    from resume.db import insert_profile

    insert_profile(pc, "resume text", ResumeProfile(seniority="s", core_skills=["python"], domains=[], past_roles=[], summary="s"))
    pc.close()
    job_id = _job(settings, salary_raw="£60,000")

    class P:
        model = "m"

        def generate_structured(self, *, system, prompt, schema, prompt_version, max_tokens=None):
            from jobs.tailor import CoverLetterOut

            parsed = CoverLetterOut(cover_letter="Hello") if schema is CoverLetterOut else TargetedEdits(rewrites=[], missing_skills=[])
            return StructuredResult(parsed=parsed, provider="p", model="m", prompt_version=prompt_version)

    docs.generate_documents(settings, job_id, provider=P())
    assert docs.recent_applications(settings) == []  # generated but not applied yet
    docs.set_application_status(settings, job_id, "applied")
    rows = docs.recent_applications(settings)
    assert len(rows) == 1 and rows[0]["company_name"] == "Acme" and rows[0]["salary_raw"] == "£60,000"
    assert {d["kind"] for d in rows[0]["documents"]} == {"resume_docx", "resume_pdf", "cover_letter_docx", "cover_letter_pdf"}
    assert all(d["exists"] for d in rows[0]["documents"])
    folder = settings.generated_dir / next(p.name for p in settings.generated_dir.iterdir())
    assert (folder / "company_details.md").read_text(encoding="utf-8").count("£60,000") == 1
    assert (folder / "job_posting.txt").is_file()


# --------------------------------------------------------------------------- fast tailoring helpers


def test_candidates_are_the_summary_and_experience_bullets_only(tmp_path):
    d = docx.Document()
    for text, bullet in [
        ("JANE DOE", False),
        ("Bengaluru, India | Requires visa sponsorship | open to relocating to the United Kingdom now", False),
        ("SUMMARY", False),
        ("An engineer with four years of experience building production machine learning systems.", False),
        ("TECHNICAL SKILLS", False),
        ("Generative AI: LLMs, RAG, LangChain, LangGraph, MCP, OpenAI APIs, Semantic Search, Prompting", True),
        ("WORK EXPERIENCE", False),
        ("Built an internal evaluation platform with semantic matching and an asynchronous backend.", True),
        ("GitHub: https://github.com/example/some-long-repository-name-that-is-over-seventy-characters-long", True),
    ]:
        p = d.add_paragraph(text)
        if bullet:
            p._p.get_or_add_pPr().get_or_add_numPr()
    path = tmp_path / "cv.docx"
    d.save(path)
    chosen = [c.text[:20] for c in select_rewrite_candidates(extract_paragraphs(path))]
    assert chosen == ["An engineer with fou", "Built an internal ev"]


class _EditProvider:
    model = "m"

    def __init__(self, first, second=None):
        self.answers = [first] + ([second] if second else [])
        self.calls = 0

    def generate_structured(self, *, system, prompt, schema, prompt_version, max_tokens=None):
        self.calls += 1
        parsed = self.answers.pop(0)
        return StructuredResult(parsed=parsed, provider="p", model="m", prompt_version=prompt_version)


_CAND = [SourceParagraph(index=4, text="Built a pipeline for processing documents at scale.")]


def test_overlong_rewrite_is_sent_back_once_and_applied_when_it_then_fits():
    long = "Built a pipeline for processing documents at scale with many extra words appended here."
    p = _EditProvider(TargetedEdits(rewrites=[Rewrite(index=4, text=long)], missing_skills=["Data modelling"]), TargetedEdits(rewrites=[Rewrite(index=4, text="Built a document pipeline at scale.")], missing_skills=[]))
    edits, missing, warnings = generate_targeted_edits(_CAND, "JOB\n\n", provider=p)
    assert edits == {4: "Built a document pipeline at scale."} and missing == ["Data modelling"] and warnings == [] and p.calls == 2


def test_rewrite_that_stays_too_long_is_dropped_with_a_warning_and_never_applied():
    long = "x" * 80
    p = _EditProvider(TargetedEdits(rewrites=[Rewrite(index=4, text=long)], missing_skills=[]), TargetedEdits(rewrites=[Rewrite(index=4, text=long)], missing_skills=[]))
    edits, _, warnings = generate_targeted_edits(_CAND, "JOB\n\n", provider=p)
    assert edits == {} and "stayed longer" in warnings[0]


def test_unknown_index_empty_and_unchanged_rewrites_are_ignored():
    p = _EditProvider(TargetedEdits(rewrites=[Rewrite(index=99, text="x"), Rewrite(index=4, text="  "), Rewrite(index=4, text=_CAND[0].text)], missing_skills=[]))
    assert generate_targeted_edits(_CAND, "JOB\n\n", provider=p)[0] == {} and p.calls == 1
