"""Tests for the SPEC's "never" rules, which otherwise hold only because no code happens to break them:
SPEC section 13 (the user performs every external action) and NFR-03 (privacy: no CV text in logs,
local-only binding, no committed secrets). If one of these fails, a boundary the SPEC promises has moved
and the change needs a deliberate decision, not just a test edit."""

from __future__ import annotations

import ast
import re
import shutil
import socket
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from jobs.db import connect as connect_jobs, insert_job
from jobs.extract import JobExtraction
from services.settings import Settings

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"


def _modules():
    for path in sorted(SRC.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        yield path.relative_to(SRC).as_posix(), ast.parse(path.read_text(encoding="utf-8"))


def _imported_names(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


# --------------------------------------------------------------------------- SPEC section 13: nothing is sent for the user

MAIL_AND_CHAT = {"smtplib", "imaplib", "poplib", "ftplib", "telnetlib", "slack_sdk", "twilio", "tweepy"}

# Every module allowed to reach the network, and why. A new entry here is a decision, not a formality.
NETWORK_MODULES = {
    "llm_provider/ollama.py": "the local Ollama server on this machine",
    "register/ingest.py": "downloads the public GOV.UK sponsor register (a read)",
    "resume/github_evidence.py": "reads the user's own public GitHub repositories (a read)",
    # These only import httpx to catch its error types; they make no calls of their own.
    "jobs/docx_tailor.py": "httpx error types only",
    "jobs/tailor.py": "httpx error types only",
    "llm_errors/__init__.py": "httpx error types only",
}
NETWORK_LIBS = {"httpx", "requests", "aiohttp", "urllib.request", "http.client", "socket", "urllib3"}


def test_no_code_can_send_mail_or_messages():
    offenders = {name: sorted(_imported_names(tree) & MAIL_AND_CHAT) for name, tree in _modules() if _imported_names(tree) & MAIL_AND_CHAT}
    assert offenders == {}, f"Sending is the user's action (SPEC section 13). Found: {offenders}"


def test_only_reviewed_modules_import_a_network_library():
    found = {name for name, tree in _modules() if _imported_names(tree) & NETWORK_LIBS}
    assert found == set(NETWORK_MODULES), (
        "The set of modules that can reach the network changed. Review the new module against SPEC section 13 "
        f"and update NETWORK_MODULES with the reason. New: {sorted(found - set(NETWORK_MODULES))}; "
        f"gone: {sorted(set(NETWORK_MODULES) - found)}"
    )


def test_only_the_local_model_client_makes_http_writes():
    """A POST/PUT/PATCH/DELETE call is how anything would be submitted. Only the Ollama client may make one."""
    offenders = []
    for name, tree in _modules():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in {"post", "put", "patch", "delete", "request"}:
                target = node.func.value
                if isinstance(target, ast.Name) and target.id == "app":  # FastAPI route decorators: @app.post(...)
                    continue
                offenders.append((name, node.lineno, node.func.attr))
    assert offenders, "expected the Ollama client's POST to be found; the scan may be broken"
    assert {name for name, _, _ in offenders} == {"llm_provider/ollama.py"}, offenders


@pytest.fixture
def settings(tmp_path):
    return Settings.for_directory(tmp_path)


def test_applying_and_discarding_make_no_outbound_connection(settings, monkeypatch):
    """Marking a job applied records it locally. It must not submit anything anywhere."""
    conn = connect_jobs(settings.jobs_db)
    try:
        ids = [insert_job(conn, "Engineer posting " * 5, JobExtraction(job_title=t, company_name="Acme", is_agency_posting=False)) for t in ("One", "Two")]
    finally:
        conn.close()

    real_connect = socket.socket.connect

    def guarded(sock, address, *args, **kwargs):
        # asyncio itself opens a loopback socket pair on Windows, so loopback is allowed, except the model's port.
        host, port = (address[0], address[1]) if isinstance(address, tuple) else (str(address), None)
        if host not in {"127.0.0.1", "::1", "localhost"} or port == 11434:
            raise AssertionError(f"an outbound connection was attempted: {address!r}")
        return real_connect(sock, address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded)
    client = TestClient(create_app(settings))
    assert client.post(f"/api/applications/{ids[0]}/action", json={"action": "applied"}).status_code == 200
    assert client.post(f"/api/applications/{ids[1]}/action", json={"action": "discarded"}).status_code == 200
    assert client.post(f"/api/jobs/{ids[0]}/sponsor-override", json={"kind": "confirmed"}).status_code == 200


# --------------------------------------------------------------------------- NFR-03: privacy and local-only

def test_the_api_and_services_never_log_or_print():
    """CV text and job text flow through src/services and src/api. With no logging there, none can leak into a log."""
    offenders = []
    for name, tree in _modules():
        if not name.startswith(("services/", "api/")):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)) and any(n.split(".")[0] == "logging" for n in _imported_names(node)):
                offenders.append(f"{name}:{node.lineno} imports logging")
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                offenders.append(f"{name}:{node.lineno} print()")
    assert offenders == [], f"NFR-03: do not log full resumes. If logging is needed, log ids and categories only, then update this test: {offenders}"


def test_the_api_binds_to_localhost_only():
    main = ast.parse((SRC / "api" / "__main__.py").read_text(encoding="utf-8"))
    hosts = [kw.value.value for node in ast.walk(main) if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "run"
             for kw in node.keywords if kw.arg == "host" and isinstance(kw.value, ast.Constant)]
    assert hosts == ["127.0.0.1"]
    start = (ROOT / "start.ps1").read_text(encoding="utf-8", errors="replace")
    assert "0.0.0.0" not in start and "127.0.0.1" in start


@pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")
def test_dotenv_is_git_ignored():
    result = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT)
    assert result.returncode == 0, ".env holds secrets and must never be committed (NFR-03)"


def test_env_example_has_names_but_no_secret_values():
    secret_name = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD)", re.IGNORECASE)
    leaked = []
    for line in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        if line.strip().startswith("#") or "=" not in line:
            continue
        name, _, value = line.partition("=")
        if secret_name.search(name) and value.strip():
            leaked.append(name.strip())
    assert leaked == [], f".env.example must not carry values for: {leaked}"
