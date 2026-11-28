"""The candidate profile: one current CV, kept until the user replaces it.

Uploading a CV (a) reads its text, (b) has the local model extract a structured profile, and only
then (c) stores the file and the profile. If the model is down or returns nothing usable, the
previous CV and profile stay exactly as they were. Older Word files are archived under
`<resume dir>/previous/`, never deleted. Nothing leaves this machine."""

from __future__ import annotations

import io
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from llm_provider import LLMProvider
from resume.db import connect as connect_profile, get_latest_profile, get_latest_raw_resume_text, insert_profile
from resume.extract import extract_profile, extract_text_from_docx
from services.jobs import IntakeError
from services.settings import Settings

MAX_UPLOAD_BYTES = 5_000_000
MIN_TEXT_CHARS = 200
ALLOWED = (".docx", ".txt", ".md")
_MARKER = "current_resume.json"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_name(filename: str) -> str:
    name = Path(filename.replace("\\", "/")).name
    name = re.sub(r"[^A-Za-z0-9._ -]+", "_", name).strip(" .") or "resume"
    return name[:120]


def _marker(settings: Settings) -> Optional[dict]:
    path = settings.resume_dir / _MARKER
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _current_docx(settings: Settings) -> Optional[Path]:
    if not settings.resume_dir.is_dir():
        return None
    files = sorted(p for p in settings.resume_dir.glob("*.docx") if not p.name.startswith("~$"))
    return files[0] if files else None


def get_profile(settings: Settings) -> dict:
    """What the Profile page shows: the parsed profile and which file it came from."""
    conn = connect_profile(settings.profile_db)
    try:
        profile = get_latest_profile(conn)
        text = get_latest_raw_resume_text(conn)
    finally:
        conn.close()
    docx_file = _current_docx(settings)
    marker = _marker(settings) or {}
    return {
        "has_resume": bool(text),
        "profile": profile.model_dump() if profile else None,
        "resume_chars": len(text) if text else 0,
        "file": {
            "name": marker.get("filename") or (docx_file.name if docx_file else None),
            "uploaded_at": marker.get("uploaded_at"),
            "has_word_template": docx_file is not None,
        } if text else None,
        "note": (
            None if docx_file or not text
            else "Only text was uploaded, so tailored resumes cannot keep your formatting. Upload a .docx to get a formatted resume."
        ),
    }


def save_resume(settings: Settings, filename: str, content: bytes, *, provider: Optional[LLMProvider] = None) -> dict:
    name = _safe_name(filename)
    ext = Path(name).suffix.lower()
    if ext not in ALLOWED:
        raise IntakeError(
            "Upload a Word (.docx) or plain text (.txt) CV. For a PDF, save it as .docx or paste the text into a .txt file.",
            category="invalid_input", retryable=False,
        )
    if not content or len(content) > MAX_UPLOAD_BYTES:
        raise IntakeError("The CV file is empty or larger than 5 MB.", category="invalid_input", retryable=False)

    if ext == ".docx":
        try:
            text = extract_text_from_docx(io.BytesIO(content))
        except Exception as exc:  # python-docx raises several unrelated types for a bad zip/xml
            raise IntakeError("That file is not a readable Word document.", category="invalid_input", retryable=False) from exc
    else:
        try:
            text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            raise IntakeError("The text file must be UTF-8.", category="invalid_input", retryable=False)
    text = text.strip()
    if len(text) < MIN_TEXT_CHARS:
        raise IntakeError("The CV has too little text to read (under 200 characters).", category="invalid_input", retryable=False)

    # The model runs before anything is written, so a failure leaves the existing CV untouched.
    try:
        profile = extract_profile(text, provider=provider)
    except SystemExit as exc:
        raise IntakeError(str(exc), category="llm_unavailable", retryable=True) from exc
    if not profile.core_skills:
        raise IntakeError(
            "The model could not find any skills in this CV, so it was not saved. Check the file has readable text and retry.",
            category="llm_unavailable", retryable=True,
        )

    resume_dir = settings.resume_dir
    resume_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = resume_dir / "previous"
    for old in list(resume_dir.glob("*.docx")):  # the tailoring template is exactly one current .docx
        archive.mkdir(exist_ok=True)
        os.replace(old, archive / f"{stamp}_{old.name}")
    if ext == ".docx":
        target = resume_dir / name
        tmp = target.with_name(f"{target.name}.{uuid.uuid4().hex}.tmp")
        tmp.write_bytes(content)
        os.replace(tmp, target)

    conn = connect_profile(settings.profile_db)
    try:
        insert_profile(conn, text, profile)
    finally:
        conn.close()
    (resume_dir / _MARKER).write_text(json.dumps({"filename": name, "uploaded_at": _now()}), encoding="utf-8")
    return get_profile(settings)
