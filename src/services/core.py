"""Service functions for Phase 1: health/config, sponsor + salary checks,
application tracking, roadmap read. Sponsor/salary/tracking delegate to
`mcp_server.tools` - already the connection-per-call wrappers over the domain
modules - so the audit trail and short-lived-connection behaviour stay in one
place."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path
from typing import Optional

from mcp_server import tools
from roadmap import db as roadmap_db
from services.settings import Settings


def _readonly_count(path: Path, table: str) -> Optional[int]:
    """Row count via a read-only connection. Never creates a missing file
    (the domain `connect()` helpers would), so health checks have no side
    effects. Returns None when the file or table is absent."""
    if not path.exists():
        return None
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=5)
        try:
            return conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
        finally:
            conn.close()
    except sqlite3.Error:
        return None


def health(settings: Settings) -> dict:
    stores = {
        "sponsors": (settings.sponsors_db, "sponsors"),
        "jobs": (settings.jobs_db, "jobs"),
        "profile": (settings.profile_db, "profiles"),
        "roadmap": (settings.roadmap_db, "milestones"),
    }
    databases = {}
    for name, (path, table) in stores.items():
        count = _readonly_count(path, table)
        databases[name] = {"exists": path.exists(), "readable": count is not None, "rows": count}
    ok = all(d["readable"] for d in databases.values())
    return {"status": "ok" if ok else "degraded", "databases": databases}


def public_config(settings: Settings) -> dict:
    """Non-secret configuration only. Secrets are reported as set/unset."""
    return {
        "databases": {
            "sponsors": str(settings.sponsors_db),
            "jobs": str(settings.jobs_db),
            "profile": str(settings.profile_db),
            "roadmap": str(settings.roadmap_db),
        },
        "generated_dir": str(settings.generated_dir),
        "gemini_api_key_set": bool(os.environ.get("GEMINI_API_KEY")),
    }


def llm_status() -> dict:
    from llm_provider import get_provider

    return get_provider().status()


def check_sponsor(settings: Settings, employer_name: Optional[str]) -> dict:
    return tools.check_sponsor(employer_name, sponsor_db=str(settings.sponsors_db))


def check_salary(job_title: str, salary_raw: Optional[str]) -> dict:
    return tools.check_salary_threshold(job_title, salary_raw)


def list_applications(settings: Settings, due_only: bool = False) -> list[dict]:
    return tools.list_applications(due_only, jobs_db=str(settings.jobs_db))


def track_application(settings: Settings, job_id: int, action: str) -> dict:
    """Raises ValueError for an unknown action or job id (see the MCP tool)."""
    return tools.track_application(job_id, action, jobs_db=str(settings.jobs_db))


def undo_application(settings: Settings, job_id: int) -> dict:
    """Raises ValueError for an unknown job id."""
    return tools.undo_application(job_id, jobs_db=str(settings.jobs_db))


def get_roadmap(settings: Settings) -> dict:
    conn = roadmap_db.connect(settings.roadmap_db)
    try:
        goal = roadmap_db.get_goal(conn)
        milestones = roadmap_db.list_milestones(conn)
        return {
            "goal": dict(goal) if goal else None,
            "milestones": [dict(m) for m in milestones],
        }
    finally:
        conn.close()
