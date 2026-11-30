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
