"""API tests against temporary SQLite databases - never the real data/ files."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from jobs.db import connect as connect_jobs
from jobs.db import insert_job
from jobs.extract import JobExtraction
from register.db import SponsorRecord, replace_all
from register.db import connect as connect_register
from register.normalize import make_match_key
from roadmap import db as roadmap_db
from services.settings import Settings


@pytest.fixture
def settings(tmp_path):
    return Settings.for_directory(tmp_path)


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings))


def _seed_sponsor(settings, name="Acme Widgets Limited"):
    conn = connect_register(settings.sponsors_db)
    try:
        replace_all(
            conn,
            [SponsorRecord(name, None, make_match_key(name), "London", "", "A rating", "Skilled Worker", "2026-11-01")],
        )
    finally:
        conn.close()


def _seed_job(settings) -> int:
    conn = connect_jobs(settings.jobs_db)
    try:
        return insert_job(
            conn,
            "raw posting text",
            JobExtraction(job_title="Data Engineer", company_name="Acme", is_agency_posting=False),
        )
    finally:
        conn.close()


def test_health_degraded_when_databases_missing_and_creates_nothing(client, settings):
    body = client.get("/api/health").json()
    assert body["status"] == "degraded"
    assert all(not d["exists"] for d in body["databases"].values())
    # Health must be side-effect free: no DB file may appear.
    assert not settings.jobs_db.exists() and not settings.sponsors_db.exists()


def test_health_ok_when_all_four_databases_exist(client, settings):
    _seed_sponsor(settings)
    _seed_job(settings)
    from resume.db import connect as connect_profile

    connect_profile(settings.profile_db).close()
    roadmap_db.connect(settings.roadmap_db).close()
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["databases"]["sponsors"]["rows"] == 1
    assert body["databases"]["jobs"]["rows"] == 1


def test_config_reports_secret_as_boolean_only(client, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "super-secret-value")
    resp = client.get("/api/config")
    assert resp.json()["gemini_api_key_set"] is True
    assert "super-secret-value" not in resp.text


def test_sponsor_check_confirmed_direct_employer(client, settings):
    _seed_sponsor(settings)
    body = client.post("/api/sponsor/check", json={"employer_name": "ACME WIDGETS LTD"}).json()
    assert body["status"] == "confirmed"


def test_sponsor_check_unknown_employer_is_not_found_and_redacted_is_cannot_verify(client, settings):
    _seed_sponsor(settings)
    assert client.post("/api/sponsor/check", json={"employer_name": "Totally Unlisted Co"}).json()["status"] == "not_found"
    # Missing/redacted employer must never be guessed.
    assert client.post("/api/sponsor/check", json={"employer_name": None}).json()["status"] == "cannot_verify"


def test_salary_check_validates_and_returns_verdict(client):
    assert client.post("/api/salary/check", json={"job_title": ""}).status_code == 422
    resp = client.post("/api/salary/check", json={"job_title": "Data Engineer", "salary_raw": None})
    assert resp.status_code == 200  # missing salary yields a verdict, not a crash


def test_applications_flow_applied_then_listed_then_unknown_job_404(client, settings):
    job_id = _seed_job(settings)
    assert client.get("/api/applications").json() == []

    applied = client.post(f"/api/applications/{job_id}/action", json={"action": "applied"})
    assert applied.status_code == 200
    assert applied.json()["applied_status"] == "applied"

    listed = client.get("/api/applications").json()
    assert [j["id"] for j in listed] == [job_id]
    assert listed[0]["due_milestone"] is None  # just applied: no reminder due yet

    assert client.post("/api/applications/9999/action", json={"action": "applied"}).status_code == 404


def test_application_action_rejects_unknown_action(client, settings):
    job_id = _seed_job(settings)
    assert client.post(f"/api/applications/{job_id}/action", json={"action": "sent"}).status_code == 422


def test_roadmap_empty_then_populated(client, settings):
    assert client.get("/api/roadmap").json() == {"goal": None, "milestones": []}
    conn = roadmap_db.connect(settings.roadmap_db)
    try:
        roadmap_db.create_goal(conn, "Secure UK sponsorship role", "2027-03-01")
        roadmap_db.insert_milestone(conn, "Dec 2026", "DSA practice", 1)
    finally:
        conn.close()
    body = client.get("/api/roadmap").json()
    assert body["goal"]["description"] == "Secure UK sponsorship role"
    assert body["milestones"][0]["title"] == "DSA practice"


def test_cors_allows_only_local_frontend_origin(client):
    ok = client.options(
        "/api/health", headers={"Origin": "http://localhost:3000", "Access-Control-Request-Method": "GET"}
    )
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:3000"
    bad = client.options(
        "/api/health", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" not in bad.headers


def test_app_data_dir_env_moves_every_store_and_the_resume_folder(tmp_path, monkeypatch):
    """The browser tests rely on this: APP_DATA_DIR must redirect all four DBs, generated files and
    the resume folder, so a test run can never touch the real data/ or cv/ folders."""
    from services.settings import Settings

    monkeypatch.setenv("APP_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("GENERATED_CV_DIR", raising=False)
    monkeypatch.delenv("RESUME_DIR", raising=False)
    s = Settings.from_env()
    assert {s.sponsors_db.parent, s.jobs_db.parent, s.profile_db.parent, s.roadmap_db.parent} == {tmp_path}
    assert s.generated_dir.parent == tmp_path and s.resume_dir.parent == tmp_path


def test_without_app_data_dir_the_defaults_are_the_project_folders(monkeypatch):
    from services.settings import Settings

    monkeypatch.delenv("APP_DATA_DIR", raising=False)
    monkeypatch.delenv("RESUME_DIR", raising=False)
    s = Settings.from_env()
    assert s.jobs_db.parent.name == "data"
    assert s.resume_dir.parts[-2:] == ("cv", "my-resume")


# ---- HTTP contract gaps found by the test-automation review (see _bmad-output/test-artifacts/automation-summary.md)


def _add_document(settings, job_id, kind, path):
    from services import documents as docs

    conn = connect_jobs(settings.jobs_db)
    try:
        conn.executescript(docs._SCHEMA)
        conn.execute(
            "INSERT INTO generated_documents (job_id, kind, input_hash, model, prompt_version, path, created_at) VALUES (?,?,?,?,?,?,?)",
            (job_id, kind, "h1", "fake-model", "v1", str(path), "2026-11-30T10:00:00+00:00"),
        )
        conn.commit()
    finally:
        conn.close()


def test_recent_applications_over_http_lists_only_applied_jobs_and_flags_missing_files(client, settings, tmp_path):
    applied = _seed_job(settings)
    never_applied = _seed_job(settings)
    folder = settings.generated_dir / "acme-job1" / "abc"
    folder.mkdir(parents=True)
    (folder / "resume.pdf").write_bytes(b"%PDF-1.4 x")
    _add_document(settings, applied, "resume_pdf", folder / "resume.pdf")
    _add_document(settings, applied, "cover_letter_pdf", folder / "cover_letter.pdf")  # file was deleted from disk
    _add_document(settings, never_applied, "resume_pdf", folder / "resume.pdf")
    assert client.post(f"/api/applications/{applied}/action", json={"action": "applied"}).status_code == 200

    rows = client.get("/api/applications/recent").json()

    assert [r["id"] for r in rows] == [applied]  # the job that was never applied to is not listed
    docs_by_kind = {d["kind"]: d for d in rows[0]["documents"]}
    assert docs_by_kind["resume_pdf"]["exists"] is True
    assert docs_by_kind["cover_letter_pdf"]["exists"] is False  # reported, not hidden and not a crash
    assert {"job_title", "company_name", "applied_at", "sponsor_status", "folder"} <= set(rows[0])


def test_recent_applications_is_an_empty_list_not_an_error_when_nothing_was_applied(client, settings):
    _seed_job(settings)
    res = client.get("/api/applications/recent")
    assert res.status_code == 200 and res.json() == []


@pytest.mark.parametrize("limit,status", [(0, 422), (-1, 422), (501, 422), (1, 200), (500, 200)])
def test_jobs_list_limit_is_bounded_over_http(client, settings, limit, status):
    _seed_job(settings)
    assert client.get(f"/api/jobs?limit={limit}").status_code == status


def test_unknown_job_is_a_404_not_a_server_error(client):
    assert client.get("/api/jobs/9999").status_code == 404


def test_unknown_document_download_is_a_404(client):
    assert client.get("/api/documents/9999/download").status_code == 404


def test_intake_rejects_a_non_http_url_with_a_non_retryable_validation_error(client):
    res = client.post("/api/jobs/intake", json={"raw_text": "Senior Data Engineer at Acme Ltd, London. " * 3, "apply_url": "ftp://example.com/job"})
    assert res.status_code == 422
    detail = res.json()["detail"]
    assert detail["category"] == "invalid_input" and detail["retryable"] is False


def test_intake_rejects_an_over_long_posting_before_calling_the_model(client):
    res = client.post("/api/jobs/intake", json={"raw_text": "x" * 60_001})
    assert res.status_code == 422


# --------------------------------------------------------------------------- the retry path: POST /api/jobs/{id}/rerun (SPEC NFR-02)

def _seed_job_for_sponsor(settings, employer="Acme Widgets Limited") -> int:
    conn = connect_jobs(settings.jobs_db)
    try:
        return insert_job(
            conn, "raw posting text " * 4,
            JobExtraction(job_title="Data Engineer", company_name=employer, is_agency_posting=False, employer_name_for_sponsor_check=employer),
        )
    finally:
        conn.close()


def _job_count(settings) -> int:
    conn = connect_jobs(settings.jobs_db)
    try:
        return conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0]
    finally:
        conn.close()


def _add_profile(settings):
    from resume.db import connect as connect_profile, insert_profile
    from resume.extract import ResumeProfile

    conn = connect_profile(settings.profile_db)
    try:
        insert_profile(conn, "resume text", ResumeProfile(seniority="senior", core_skills=["python"], domains=["data"], past_roles=["DE"], summary="s"))
    finally:
        conn.close()


def test_rerun_unknown_job_is_a_404(client):
    assert client.post("/api/jobs/999/rerun").status_code == 404


def test_rerun_recomputes_the_sponsor_check_without_creating_a_second_job(client, settings):
    job_id = _seed_job_for_sponsor(settings)
    first = client.post(f"/api/jobs/{job_id}/rerun").json()
    assert first["sponsor"]["status"] == "not_found"

    _seed_sponsor(settings)  # the register is refreshed later
    second = client.post(f"/api/jobs/{job_id}/rerun")
    assert second.status_code == 200 and second.json()["sponsor"]["status"] == "confirmed"
    assert _job_count(settings) == 1  # a retry never duplicates the job


def test_rerun_never_overwrites_the_users_override(client, settings):
    job_id = _seed_job_for_sponsor(settings)
    assert client.post(f"/api/jobs/{job_id}/sponsor-override", json={"kind": "not_applicable", "note": "Role is in Germany"}).status_code == 200
    again = client.post(f"/api/jobs/{job_id}/rerun").json()
    assert again["sponsor_override"]["kind"] == "not_applicable" and again["sponsor_override"]["note"] == "Role is in Germany"


def test_rerun_records_a_retryable_match_failure_and_a_later_rerun_recovers(client, settings, monkeypatch):
    import services.jobs as job_service
    from types import SimpleNamespace

    _seed_sponsor(settings)
    _add_profile(settings)
    job_id = _seed_job_for_sponsor(settings)

    def model_down(*args, **kwargs):
        raise SystemExit("Cannot reach Ollama. Start Ollama, then retry.")

    monkeypatch.setattr(job_service, "score_job_match", model_down)
    failed = client.post(f"/api/jobs/{job_id}/rerun")
    assert failed.status_code == 200  # the failure is data on the job, not a server error
    body = failed.json()
    assert body["stage_error"]["stage"] == "match" and body["stage_error"]["retryable"] is True
    assert body["sponsor"]["status"] == "confirmed" and body["match"]["score"] is None  # other stages survive; no fake score
    match_times = body["stage_times"]["match"]
    assert match_times["started_at"] and match_times["finished_at"] is None  # it started, and never finished
    assert body["stage_times"]["sponsor"]["started_at"] <= body["stage_times"]["sponsor"]["finished_at"]

    monkeypatch.setattr(job_service, "score_job_match", lambda *a, **k: SimpleNamespace(score=74, matched_skills=["python"], missing_skills=[], reasoning="ok"))
    recovered = client.post(f"/api/jobs/{job_id}/rerun").json()
    assert recovered["stage_error"] is None and recovered["match"]["score"] == 74
    assert _job_count(settings) == 1


# ---- delete a job (web only)


def test_delete_job_removes_it_and_a_second_attempt_is_a_404(client, settings):
    job_id = _seed_job(settings)
    res = client.post(f"/api/jobs/{job_id}/delete", json={})
    assert res.status_code == 200
    assert res.json() == {"deleted": True, "job_id": job_id, "company_name": "Acme", "job_title": "Data Engineer", "files_removed": 0}
    assert client.get(f"/api/jobs/{job_id}").status_code == 404
    assert client.post(f"/api/jobs/{job_id}/delete", json={}).status_code == 404
    assert client.post("/api/jobs/999/delete", json={}).status_code == 404


def test_deleting_an_applied_job_needs_the_company_typed(client, settings):
    job_id = _seed_job(settings)
    assert client.post(f"/api/applications/{job_id}/action", json={"action": "applied"}).status_code == 200

    refused = client.post(f"/api/jobs/{job_id}/delete", json={})
    assert refused.status_code == 409
    assert refused.json()["detail"]["category"] == "confirmation_required" and "Acme" in refused.json()["detail"]["message"]
    assert client.post(f"/api/jobs/{job_id}/delete", json={"confirm_text": "wrong"}).status_code == 409
    assert client.get(f"/api/jobs/{job_id}").status_code == 200  # still there

    assert client.post(f"/api/jobs/{job_id}/delete", json={"confirm_text": " ACME "}).status_code == 200
    assert client.get(f"/api/jobs/{job_id}").status_code == 404


def test_delete_is_a_post_only_route(client, settings):
    job_id = _seed_job(settings)
    assert client.delete(f"/api/jobs/{job_id}").status_code == 405  # the verb is not routed, so CORS stays GET/POST
    assert client.get(f"/api/jobs/{job_id}").status_code == 200


def test_delete_accepts_a_long_confirmation_but_not_an_absurd_one(client, settings):
    job_id = _seed_job(settings)
    assert client.post(f"/api/jobs/{job_id}/delete", json={"confirm_text": "x" * 1001}).status_code == 422
    assert client.get(f"/api/jobs/{job_id}").status_code == 200
    assert client.post(f"/api/jobs/{job_id}/delete", json={"confirm_text": "x" * 1000}).status_code == 200


def test_a_lookup_bug_inside_delete_is_a_server_error_not_a_404(client, settings, monkeypatch):
    from services import documents as doc_service

    job_id = _seed_job(settings)

    def broken(*args, **kwargs):
        raise IndexError("No item with that key")  # what sqlite3.Row raises, and a LookupError subclass

    monkeypatch.setattr(doc_service, "delete_job_application", broken)
    with pytest.raises(IndexError):
        client.post(f"/api/jobs/{job_id}/delete", json={})


# ---- what the advert says about sponsorship


def _set_posting(settings, job_id, text):
    conn = connect_jobs(settings.jobs_db)
    try:
        conn.execute("UPDATE jobs SET raw_text = ? WHERE id = ?", (text, job_id))
        conn.commit()
    finally:
        conn.close()


def test_a_stored_job_carries_the_adverts_refusal_in_list_detail_and_recent_without_a_rerun(client, settings):
    _seed_sponsor(settings, "Acme Limited")
    refusing = _seed_job(settings)
    silent = _seed_job(settings)
    _set_posting(settings, refusing, "A great role.\nWe are unable to provide visa sponsorship.")

    listed = {j["id"]: j for j in client.get("/api/jobs").json()}
    assert listed[refusing]["sponsorship_flag"] == "refused" and listed[silent]["sponsorship_flag"] is None
    assert "raw_text" not in listed[refusing]  # the list payload does not carry posting text

    detail = client.get(f"/api/jobs/{refusing}").json()
    assert detail["sponsorship_statement"] == {"level": "refused", "sentences": ["We are unable to provide visa sponsorship."]}
    assert client.get(f"/api/jobs/{silent}").json()["sponsorship_statement"] is None

    # A warning only: it blocks nothing and changes no stored result.
    assert client.post(f"/api/applications/{refusing}/action", json={"action": "applied"}).status_code == 200
    recent = client.get("/api/applications/recent").json()
    assert recent[0]["sponsorship_flag"] == "refused" and "raw_text" not in recent[0]


def test_the_adverts_refusal_sits_beside_a_register_match_and_leaves_stage_and_review_items_alone(client, settings):
    _seed_sponsor(settings, "Acme Limited")
    job_id = _seed_job(settings)
    conn = connect_jobs(settings.jobs_db)
    try:
        conn.execute("UPDATE jobs SET employer_name_for_sponsor_check = 'Acme Limited' WHERE id = ?", (job_id,))
        conn.commit()
    finally:
        conn.close()
    from services.jobs import run_pipeline

    before = run_pipeline(settings, job_id, skip_match=True)
    _set_posting(settings, job_id, "No visa sponsorship.")
    after = run_pipeline(settings, job_id, skip_match=True)
    assert after["sponsor"]["status"] == "confirmed" and after["sponsorship_statement"]["level"] == "refused"
    assert (after["workflow_stage"], after["unresolved"]) == (before["workflow_stage"], before["unresolved"])
