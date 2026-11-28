"""Tests for the `skip-sponsor-check` CLI command: the SKIPPED sponsor verdict lets a job bypass
the UK sponsor register check when the posting has no UK right-to-work requirement at all.
Exercised through the real CLI wiring (`build_parser()`/`args.func`, same convention as
test_jobs_cli.py)."""

from __future__ import annotations

from pathlib import Path

from jobs.cli import build_parser
from jobs.db import connect as connect_jobs
from jobs.db import get_job, insert_job
from jobs.extract import JobExtraction
from jobs.sponsor_check import REMOTE_ANYWHERE_SKIP_REASON, SKIPPED

def _run(argv: list[str]) -> None:
    args = build_parser().parse_args(argv)
    args.func(args)


def _make_job(jobs_db_path: Path, *, company_name="Acme AI") -> int:
    conn = connect_jobs(jobs_db_path)
    try:
        job_id = insert_job(
            conn, "job posting text", JobExtraction(job_title="AI Engineer", company_name=company_name, is_agency_posting=False)
        )
    finally:
        conn.close()
    return job_id


def test_skip_sponsor_check_sets_skipped_status_and_shared_reason(tmp_path):
    jobs_db = tmp_path / "jobs.db"
    job_id = _make_job(jobs_db, company_name="Fully Remote Co")

    _run(["skip-sponsor-check", str(job_id), "--db", str(jobs_db)])

    conn = connect_jobs(jobs_db)
    try:
        job = get_job(conn, job_id)
    finally:
        conn.close()

    assert job["sponsor_status"] == SKIPPED
    assert job["sponsor_reason"] == REMOTE_ANYWHERE_SKIP_REASON
    assert job["sponsor_matched_name"] == "Fully Remote Co"


def test_skip_sponsor_check_undo_clears_the_skip(tmp_path):
    jobs_db = tmp_path / "jobs.db"
    job_id = _make_job(jobs_db)

    _run(["skip-sponsor-check", str(job_id), "--db", str(jobs_db)])
    _run(["skip-sponsor-check", str(job_id), "--undo", "--db", str(jobs_db)])

    conn = connect_jobs(jobs_db)
    try:
        job = get_job(conn, job_id)
    finally:
        conn.close()

    assert job["sponsor_status"] is None
    assert job["sponsor_reason"] is None


def test_skip_sponsor_check_unknown_job_id_raises_system_exit(tmp_path):
    jobs_db = tmp_path / "jobs.db"
    connect_jobs(jobs_db).close()

    try:
        _run(["skip-sponsor-check", "999", "--db", str(jobs_db)])
    except SystemExit as exc:
        assert "999" in str(exc)
    else:
        raise AssertionError("expected SystemExit for an unknown job id")
