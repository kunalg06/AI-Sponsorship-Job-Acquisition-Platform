from __future__ import annotations

import importlib.util
import sqlite3
from pathlib import Path

import pytest

from jobs.db import connect as connect_jobs, insert_job
from jobs.extract import JobExtraction
from services.settings import Settings

_spec = importlib.util.spec_from_file_location("backup_restore", Path(__file__).resolve().parents[1] / "scripts" / "backup_restore.py")
br = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(br)


@pytest.fixture
def settings(tmp_path):
    s = Settings.for_directory(tmp_path / "live")
    s.resume_dir.mkdir(parents=True)
    (s.resume_dir / "cv.docx").write_bytes(b"cv-bytes")
    conn = connect_jobs(s.jobs_db)
    insert_job(conn, "raw", JobExtraction(job_title="Keep Me", is_agency_posting=False))
    conn.close()
    return s


def _titles(path):
    c = sqlite3.connect(path)
    try:
        return [r[0] for r in c.execute("SELECT job_title FROM jobs")]
    finally:
        c.close()


def test_backup_then_restore_brings_data_back_and_saves_a_safety_copy(settings, tmp_path):
    dest = tmp_path / "backups"
    snap = br.backup(settings, dest)
    assert (snap / "jobs.db").exists() and (snap / "manifest.json").exists() and (snap / "my-resume" / "cv.docx").exists()

    conn = connect_jobs(settings.jobs_db)
    conn.execute("DELETE FROM jobs")
    conn.commit()
    conn.close()
    (settings.resume_dir / "cv.docx").write_bytes(b"changed")

    safety = br.restore(settings, snap, dest, api_port=1)  # nothing listens on port 1
    assert _titles(settings.jobs_db) == ["Keep Me"]
    assert (settings.resume_dir / "cv.docx").read_bytes() == b"cv-bytes"
    assert _titles(safety / "jobs.db") == []  # what was replaced is recoverable


def test_backup_is_consistent_while_a_writer_has_uncheckpointed_wal_data(settings, tmp_path):
    writer = connect_jobs(settings.jobs_db)
    writer.execute("PRAGMA journal_mode=WAL")
    insert_job(writer, "raw2", JobExtraction(job_title="In WAL", is_agency_posting=False))
    snap = br.backup(settings, tmp_path / "b")
    writer.close()
    assert sorted(_titles(snap / "jobs.db")) == ["In WAL", "Keep Me"]


def test_restore_refuses_when_app_running_or_source_invalid(settings, tmp_path):
    snap = br.backup(settings, tmp_path / "b")
    with pytest.raises(SystemExit, match="not a backup"):
        br.restore(settings, tmp_path, tmp_path / "b", api_port=1)
    import socket

    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen()
    with pytest.raises(SystemExit, match="running"):
        br.restore(settings, snap, tmp_path / "b", api_port=srv.getsockname()[1])
    srv.close()


def test_restore_aborts_before_changing_anything_if_backup_is_damaged(settings, tmp_path):
    snap = br.backup(settings, tmp_path / "b")
    (snap / "jobs.db").write_bytes(b"this is not a database" * 100)
    with pytest.raises(SystemExit, match="damaged|not a database|encrypted"):
        br.restore(settings, snap, tmp_path / "b", api_port=1)
    assert _titles(settings.jobs_db) == ["Keep Me"]


def test_cli_requires_yes_to_restore(settings, tmp_path, monkeypatch):
    snap = br.backup(settings, tmp_path / "b")
    monkeypatch.setattr(br.Settings, "from_env", classmethod(lambda cls: settings))
    assert br.main(["restore", str(snap), "--dest", str(tmp_path / "b")]) == 1
