"""Phase 6 acceptance: restart, missing Ollama, empty/malformed input, locking.
Temp databases only; no real model."""

from __future__ import annotations

import base64
import sqlite3

import httpx
import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from jobs.extract import JobExtraction
from llm_provider import OllamaProvider
from services import jobs as svc
from services.settings import Settings

POSTING = "Data Engineer at Acme Widgets Limited in London. Salary £70,000. Build data pipelines in Python. " * 2
EXTRACTION = JobExtraction(job_title="Data Engineer", company_name="Acme Widgets Limited", is_agency_posting=False, location="London", salary_raw="£70,000", employer_name_for_sponsor_check="Acme Widgets Limited")


@pytest.fixture
def settings(tmp_path):
    return Settings.for_directory(tmp_path)


def test_data_survives_an_application_restart(settings, monkeypatch):
    monkeypatch.setattr(svc, "extract_job", lambda text, provider=None: EXTRACTION)
    first = TestClient(create_app(settings))
    job_id = first.post("/api/jobs/intake", json={"raw_text": POSTING}).json()["job_id"]
    second = TestClient(create_app(settings))  # a fresh process would build a fresh app on the same files
    assert second.get(f"/api/jobs/{job_id}").json()["extracted"]["job_title"] == "Data Engineer"
    assert second.get("/api/health").json()["databases"]["jobs"]["rows"] == 1


def test_missing_ollama_reports_clearly_and_intake_stores_nothing(settings):
    dead = OllamaProvider(host="http://127.0.0.1:9", timeout_s=1, http_client=httpx.Client(timeout=1))
    status = dead.status()
    assert status["reachable"] is False and status["hint"]
    with pytest.raises(svc.IntakeError) as err:
        svc.intake_text(settings, POSTING, provider=dead)
    assert err.value.retryable and err.value.category == "llm_unavailable"
    assert svc.list_jobs(settings) == []


@pytest.mark.parametrize("body", [{"raw_text": ""}, {"raw_text": "   \n  "}, {"raw_text": "short"}, {}])
def test_empty_or_missing_input_is_a_validation_error_not_a_crash(settings, body):
    res = TestClient(create_app(settings)).post("/api/jobs/intake", json=body)
    assert res.status_code == 422


def _import(client, name, raw: bytes):
    return client.post("/api/jobs/import", json={"filename": name, "content_base64": base64.b64encode(raw).decode()})


@pytest.mark.parametrize(
    "name,raw",
    [("d.csv", b""), ("d.csv", b"\x00\x01\x02\xff\xfe"), ("d.xlsx", b"not a zip at all"), ("d.csv", b"Company\nAcme\n"), ("d.pdf", b"x")],
)
def test_malformed_imports_fail_cleanly_and_change_nothing(settings, name, raw):
    client = TestClient(create_app(settings))
    res = _import(client, name, raw)
    assert res.status_code in (422, 501)
    assert res.json()["detail"]["message"]
    assert client.get("/api/jobs").json() == []


def test_import_with_some_bad_rows_imports_the_good_ones_and_reports_the_rest(settings):
    csv = b"Company,Role Title,Location\nAcme Widgets Limited,Data Engineer,London\n,,\nBeta Ltd,,Leeds\nGamma Ltd,Analyst,Leeds\n"
    report = _import(TestClient(create_app(settings)), "d.csv", csv).json()
    assert [r["company"] for r in report["imported"]] == ["Acme Widgets Limited", "Gamma Ltd"]
    assert [s["row"] for s in report["skipped"]] == [4]


def test_locked_database_gives_a_retryable_503_not_a_traceback(settings, monkeypatch):
    monkeypatch.setattr(svc, "extract_job", lambda text, provider=None: EXTRACTION)
    monkeypatch.setattr("jobs.db.BUSY_TIMEOUT_MS", 200)
    client = TestClient(create_app(settings), raise_server_exceptions=False)
    client.get("/api/jobs")  # create the schema first
    blocker = sqlite3.connect(settings.jobs_db, timeout=1)
    blocker.execute("BEGIN EXCLUSIVE")
    try:
        res = client.post("/api/jobs/intake", json={"raw_text": POSTING})
    finally:
        blocker.rollback()
        blocker.close()
    assert res.status_code == 503
    assert res.json()["detail"]["category"] == "database_busy" and res.json()["detail"]["retryable"] is True
    again = client.post("/api/jobs/intake", json={"raw_text": POSTING})
    assert again.status_code == 200 and again.json()["outcome"] == "created"


def test_duplicate_paste_never_creates_a_second_row(settings, monkeypatch):
    monkeypatch.setattr(svc, "extract_job", lambda text, provider=None: EXTRACTION)
    client = TestClient(create_app(settings))
    client.post("/api/jobs/intake", json={"raw_text": POSTING})
    for _ in range(3):
        assert client.post("/api/jobs/intake", json={"raw_text": POSTING}).json()["outcome"] == "duplicate_review"
    assert len(client.get("/api/jobs").json()) == 1


def test_api_only_accepts_local_origins(settings):
    client = TestClient(create_app(settings))
    ok = client.get("/api/health", headers={"Origin": "http://127.0.0.1:3000"})
    assert ok.headers.get("access-control-allow-origin") == "http://127.0.0.1:3000"
    bad = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in bad.headers
