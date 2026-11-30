"""Phase 4 workflow tests: intake, duplicate review, pipeline stages, digest import.
All against temp databases and a fake LLM provider - never Ollama or data/."""

from __future__ import annotations

import base64
import io
import json

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from jobs.db import insert_job
from jobs.extract import JobExtraction
from jobs.match_score import MatchScore
from llm_provider import LLMUnavailable
from llm_provider.base import StructuredResult
from register.db import SponsorRecord, replace_all
from register.db import connect as connect_register
from register.normalize import make_match_key
from resume.db import connect as connect_profile
from services import jobs as svc
from services.settings import Settings

POSTING = "Senior Data Engineer at Acme Widgets Limited, London. Salary 75000. Build pipelines. " * 2


class FakeProvider:
    def __init__(self, extraction=None, score=82, fail=False):
        self.extraction = extraction
        self.score = score
        self.fail = fail
        self.calls = 0

    def generate_structured(self, *, system, prompt, schema, prompt_version):
        self.calls += 1
        if self.fail:
            raise LLMUnavailable("Ollama is not running")
        if schema is JobExtraction:
            parsed = self.extraction
        else:
            parsed = MatchScore(score=self.score, matched_skills=["python"], missing_skills=["dbt"], reasoning="ok")
        return StructuredResult(parsed=parsed, provider="fake", model="fake", prompt_version=prompt_version)

    def status(self):
        return {}


EXTRACTION = JobExtraction(
    job_title="Senior Data Engineer", company_name="Acme Widgets Limited", is_agency_posting=False,
    location="London", salary_raw="£75,000", employer_name_for_sponsor_check="Acme Widgets Limited",
)


@pytest.fixture
def settings(tmp_path):
    s = Settings.for_directory(tmp_path)
    conn = connect_register(s.sponsors_db)
    try:
        name = "Acme Widgets Limited"
        replace_all(conn, [SponsorRecord(name, None, make_match_key(name), "London", "", "A rating", "Skilled Worker", "2026-11-01")])
    finally:
        conn.close()
    return s


def _add_profile(settings):
    from resume.extract import ResumeProfile
    from resume.db import insert_profile

    conn = connect_profile(settings.profile_db)
    try:
        insert_profile(conn, "resume text", ResumeProfile(seniority="senior", core_skills=["python"], domains=["data"], past_roles=["DE"], summary="s"))
    finally:
        conn.close()


def _intake(settings, **kw):
    return svc.intake_text(settings, POSTING, provider=FakeProvider(EXTRACTION), **kw)


# ---- normalisation


def test_fingerprint_ignores_case_legal_suffix_and_punctuation():
    a = svc.fingerprint("Acme Widgets Ltd.", "Senior Data Engineer", "London", None)
    b = svc.fingerprint("ACME WIDGETS LIMITED", "senior data-engineer", "london", None)
    assert a == b


def test_canonical_url_drops_tracking_and_fragment_and_rejects_non_http():
    assert svc.canonical_url("HTTPS://Example.com/job/1/?utm_source=x&id=3#top") == "https://example.com/job/1?id=3"
    assert svc.canonical_url("javascript:alert(1)") == ""
    assert svc.canonical_url("not a url") == ""


# ---- intake and duplicates


def test_intake_creates_job_and_never_fetches_the_url(settings):
    result = _intake(settings, apply_url="https://example.com/jobs/1")
    assert result["outcome"] == "created"
    detail = svc.job_detail(settings, result["job_id"])
    assert detail["workflow_stage"] == "EXTRACTED"
    assert detail["apply_url"] == "https://example.com/jobs/1"
    assert detail["raw_text"] == POSTING.strip()


def test_duplicate_is_reviewed_not_silently_inserted_then_confirmable_without_second_llm_call(settings):
    first = _intake(settings)
    provider = FakeProvider(EXTRACTION)
    second = svc.intake_text(settings, POSTING, provider=provider)
    assert second["outcome"] == "duplicate_review"
    assert second["duplicates"][0]["id"] == first["job_id"]
    assert len(svc.list_jobs(settings)) == 1

    confirmed = svc.intake_text(
        settings, POSTING, extraction=JobExtraction(**second["extraction"]), confirm_new=True, provider=provider
    )
    assert confirmed["outcome"] == "created"
    assert provider.calls == 1  # only the first (review) extraction used the model
    assert len(svc.list_jobs(settings)) == 2


def test_same_company_different_role_is_not_a_duplicate(settings):
    _intake(settings)
    other = EXTRACTION.model_copy(update={"job_title": "Marketing Manager"})
    result = svc.intake_text(settings, POSTING, provider=FakeProvider(other))
    assert result["outcome"] == "created"


def test_unnamed_employer_postings_are_not_merged_by_title_alone(settings):
    redacted = EXTRACTION.model_copy(update={"company_name": None, "employer_name_for_sponsor_check": None})
    svc.intake_text(settings, POSTING, provider=FakeProvider(redacted))
    again = svc.intake_text(settings, POSTING, provider=FakeProvider(redacted.model_copy(update={"location": "Leeds"})))
    assert again["outcome"] == "created"


@pytest.mark.parametrize("text", ["", "   ", "too short"])
def test_empty_or_tiny_input_is_rejected_with_no_model_call(settings, text):
    provider = FakeProvider(EXTRACTION)
    with pytest.raises(svc.IntakeError) as err:
        svc.intake_text(settings, text, provider=provider)
    assert err.value.category == "invalid_input" and not err.value.retryable
    assert provider.calls == 0


def test_bad_url_is_rejected(settings):
    with pytest.raises(svc.IntakeError):
        _intake(settings, apply_url="ftp://x")


def test_model_down_is_a_retryable_error_and_stores_nothing(settings):
    with pytest.raises(svc.IntakeError) as err:
        svc.intake_text(settings, POSTING, provider=FakeProvider(fail=True))
    assert err.value.retryable and err.value.category == "llm_unavailable"
    assert svc.list_jobs(settings) == []


# ---- pipeline


def test_pipeline_runs_all_stages_and_records_evidence(settings):
    _add_profile(settings)
    job_id = _intake(settings)["job_id"]
    detail = svc.run_pipeline(settings, job_id, provider=FakeProvider(score=82))
    assert detail["sponsor"]["status"] == "confirmed"
    assert detail["sponsor"]["matched_name"] == "Acme Widgets Limited"
    assert detail["salary"] == {"text": "£75,000"}  # copied from the posting; no threshold table is applied
    assert detail["match"]["score"] == 82 and detail["match"]["matched_skills"] == ["python"]
    assert detail["workflow_stage"] in ("READY_FOR_USER_REVIEW", "REVIEW_REQUIRED")
    assert detail["stage_error"] is None
    assert "not legal advice" in detail["disclaimer"]


def test_agency_post_with_no_client_stays_cannot_verify_and_needs_review(settings):
    redacted = EXTRACTION.model_copy(update={"company_name": None, "employer_name_for_sponsor_check": None, "is_agency_posting": True, "agency_name": "Recruit Co"})
    job_id = svc.intake_text(settings, POSTING, provider=FakeProvider(redacted))["job_id"]
    detail = svc.run_pipeline(settings, job_id, provider=FakeProvider())
    assert detail["sponsor"]["status"] == "cannot_verify"
    assert detail["workflow_stage"] == "REVIEW_REQUIRED"
    assert any("Employer is not identified" in u for u in detail["unresolved"])


def test_no_profile_leaves_match_unscored_not_zero(settings):
    job_id = _intake(settings)["job_id"]
    detail = svc.run_pipeline(settings, job_id, provider=FakeProvider())
    assert detail["match"]["score"] is None
    assert any("Not scored" in u for u in detail["unresolved"])


def test_match_failure_is_recorded_with_stage_and_retryability_and_other_stages_survive(settings):
    _add_profile(settings)
    job_id = _intake(settings)["job_id"]
    detail = svc.run_pipeline(settings, job_id, provider=FakeProvider(fail=True))
    assert detail["stage_error"]["stage"] == "match" and detail["stage_error"]["retryable"] is True
    assert detail["sponsor"]["status"] == "confirmed"
    retried = svc.run_pipeline(settings, job_id, provider=FakeProvider(score=70))
    assert retried["stage_error"] is None and retried["match"]["score"] == 70


def _t(value):
    """Parse a stored stage time; fails the test if it is not a timezone-aware UTC timestamp."""
    from datetime import datetime, timedelta

    parsed = datetime.fromisoformat(value)
    assert parsed.tzinfo is not None and parsed.utcoffset() == timedelta(0)
    return parsed


def test_every_stage_records_a_start_and_a_finish_time_in_order(settings):
    """SPEC NFR-02: each stage records status, start/end time and errors."""
    from datetime import datetime, timedelta, timezone

    _add_profile(settings)
    before = datetime.now(timezone.utc) - timedelta(seconds=2)
    job_id = _intake(settings)["job_id"]

    detail = svc.run_pipeline(settings, job_id, provider=FakeProvider(score=70))
    times = detail["stage_times"]
    last_end = before
    for stage in ("sponsor", "salary", "match"):
        start, end = _t(times[stage]["started_at"]), _t(times[stage]["finished_at"])
        assert last_end <= start <= end, stage  # each stage starts after the previous one ended, and ends after it started
        last_end = end
    assert last_end <= datetime.now(timezone.utc) + timedelta(seconds=2)


def test_a_failed_retry_records_a_start_and_an_error_time_and_does_not_fake_a_finish(settings):
    _add_profile(settings)
    job_id = _intake(settings)["job_id"]
    svc.run_pipeline(settings, job_id, provider=FakeProvider(score=70))  # a first, successful run
    first_finish = svc.job_detail(settings, job_id)["stage_times"]["match"]["finished_at"]

    failed = svc.run_pipeline(settings, job_id, provider=FakeProvider(fail=True))
    match = failed["stage_times"]["match"]
    assert _t(match["started_at"]) > _t(first_finish)  # the retry started later...
    assert match["finished_at"] == first_finish  # ...and did not overwrite the earlier finish: it never finished
    assert _t(failed["stage_error"]["at"]) >= _t(match["started_at"])  # the failure is timed too

    recovered = svc.run_pipeline(settings, job_id, provider=FakeProvider(score=75))["stage_times"]["match"]
    assert _t(recovered["finished_at"]) >= _t(recovered["started_at"]) > _t(match["started_at"])


def test_a_stage_that_did_not_run_has_no_times(settings):
    job_id = _intake(settings)["job_id"]  # no profile on file, so the match stage never runs
    times = svc.run_pipeline(settings, job_id)["stage_times"]
    assert times["match"] == {"started_at": None, "finished_at": None}
    assert times["sponsor"]["started_at"] and times["salary"]["finished_at"]


def test_a_jobs_database_from_before_stage_start_times_gains_the_columns(tmp_path):
    from jobs.db import connect

    path = tmp_path / "old.db"
    conn = connect(path)
    job_id = insert_job(conn, "old posting " * 5, JobExtraction(job_title="Old Role", company_name="Acme", is_agency_posting=False))
    with conn:
        conn.execute("UPDATE jobs SET sponsor_checked_at = '2026-01-01T00:00:00+00:00' WHERE id = ?", (job_id,))
        for column in ("sponsor_started_at", "salary_started_at", "match_started_at"):
            conn.execute(f"ALTER TABLE jobs DROP COLUMN {column}")  # what a database from before this change looks like
    conn.close()

    conn = connect(path)  # opening it adds the missing columns
    try:
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
        assert {"sponsor_started_at", "salary_started_at", "match_started_at"} <= columns
        row = conn.execute("SELECT job_title, sponsor_checked_at, sponsor_started_at FROM jobs WHERE id = ?", (job_id,)).fetchone()
        assert row["job_title"] == "Old Role" and row["sponsor_checked_at"] == "2026-01-01T00:00:00+00:00" and row["sponsor_started_at"] is None
    finally:
        conn.close()


def test_match_score_is_clamped_to_0_100(settings):
    from jobs.match_score import score_job_match
    from resume.extract import ResumeProfile

    profile = ResumeProfile(seniority="s", core_skills=["x"], domains=[], past_roles=[], summary="s")
    out = score_job_match("jd", profile, provider=FakeProvider(score=250))
    assert out.score == 100


# ---- digest import

HEADER = "Match %,Company,Role Title,Location,Sponsor Status,Posted Date,Days Since Posted,Salary,Apply,Job URL,Date Found,Notes\n"


def _csv(*rows: str) -> bytes:
    return (HEADER + "\n".join(rows) + "\n").encode()


def test_import_preserves_source_values_and_keeps_scores_separate(settings):
    row = "88%,Acme Widgets Limited,Data Engineer,London,Confirmed,2026-11-20,7,\"£70,000\",yes,https://acme.example/jobs/9,2026-11-27,great fit"
    report = svc.import_digest(settings, "digest.csv", _csv(row))
    assert len(report["imported"]) == 1 and not report["skipped"]
    detail = svc.job_detail(settings, report["imported"][0]["job_id"])
    assert detail["imported"]["match_score"] == 88
    assert detail["imported"]["sponsor_status"] == "Confirmed"
    assert detail["imported"]["notes"] == "great fit"
    assert detail["imported"]["row"]["Salary"] == "£70,000"
    assert detail["match"]["score"] is None  # platform score not overwritten by, or derived from, the import
    assert detail["sponsor"]["status"] == "confirmed"  # independently checked against the register


def test_import_reports_duplicates_blank_rows_and_missing_columns(settings):
    ok = "80,Acme Widgets Limited,Data Engineer,London,,,,,,,,"
    report = svc.import_digest(settings, "d.csv", _csv(ok, ok, ",,Orphan Role,,,,,,,,,"))
    assert len(report["imported"]) == 1
    assert report["duplicates"][0]["row"] == 3
    assert report["skipped"][0]["row"] == 4
    again = svc.import_digest(settings, "d.csv", _csv(ok))
    assert again["imported"] == [] and len(again["duplicates"]) == 1


def test_import_without_required_columns_fails_clearly(settings):
    with pytest.raises(svc.IntakeError, match="Role Title"):
        svc.import_digest(settings, "d.csv", b"Company,Location\nAcme,London\n")


def test_import_rejects_wrong_type_and_empty_file(settings):
    with pytest.raises(svc.IntakeError):
        svc.import_digest(settings, "d.txt", b"x")
    with pytest.raises(svc.IntakeError):
        svc.import_digest(settings, "d.csv", b"")


def test_import_reads_xlsx_with_fractional_match_values(settings):
    import openpyxl

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(HEADER.strip().split(","))
    ws.append([0.85, "Acme Widgets Limited", "ML Engineer", "London", "Confirmed", "2026-11-20", 7, "£80,000", "", "", "", "n"])
    buf = io.BytesIO()
    wb.save(buf)
    report = svc.import_digest(settings, "d.xlsx", buf.getvalue())
    assert svc.job_detail(settings, report["imported"][0]["job_id"])["imported"]["match_score"] == 85


# ---- API surface


def test_api_intake_import_and_detail(settings, monkeypatch):
    client = TestClient(create_app(settings))
    monkeypatch.setattr(svc, "extract_job", lambda text, provider=None: EXTRACTION)
    monkeypatch.setattr(svc, "score_job_match", lambda *a, **k: MatchScore(score=75, matched_skills=[], missing_skills=[], reasoning="r"))
    created = client.post("/api/jobs/intake", json={"raw_text": POSTING}).json()
    assert created["outcome"] == "created" and created["job"]["sponsor"]["status"] == "confirmed"
    dup = client.post("/api/jobs/intake", json={"raw_text": POSTING}).json()
    assert dup["outcome"] == "duplicate_review"
    assert client.get(f"/api/jobs/{created['job_id']}").json()["extracted"]["job_title"] == "Senior Data Engineer"
    assert client.get("/api/jobs/9999").status_code == 404
    assert client.post("/api/jobs/intake", json={"raw_text": "x"}).status_code == 422
    body = {"filename": "d.csv", "content_base64": base64.b64encode(_csv("70,Beta Ltd,Analyst,Leeds,,,,,,,,")).decode()}
    assert client.post("/api/jobs/import", json=body).json()["imported"][0]["company"] == "Beta Ltd"
    assert client.post("/api/jobs/import", json={"filename": "d.csv", "content_base64": "!!!"}).status_code == 422
    assert len(client.get("/api/jobs").json()) == 2


def test_api_reports_model_down_as_retryable_503(settings, monkeypatch):
    client = TestClient(create_app(settings))

    def boom(text, provider=None):
        raise SystemExit("Job extraction failed: Ollama is not running")

    monkeypatch.setattr(svc, "extract_job", boom)
    res = client.post("/api/jobs/intake", json={"raw_text": POSTING})
    assert res.status_code == 503 and res.json()["detail"]["retryable"] is True


def test_job_ttl_expiry_is_off_by_default(settings, monkeypatch):
    from datetime import datetime, timedelta, timezone
    from jobs.db import connect

    job_id = _intake(settings)["job_id"]
    conn = connect(settings.jobs_db)
    conn.execute("UPDATE jobs SET created_at=?", ((datetime.now(timezone.utc) - timedelta(days=400)).isoformat(),))
    conn.commit()
    conn.close()
    assert len(svc.list_jobs(settings)) == 1
    monkeypatch.setenv("JOBS_TTL_DAYS", "30")
    assert svc.list_jobs(settings) == []
    assert job_id
