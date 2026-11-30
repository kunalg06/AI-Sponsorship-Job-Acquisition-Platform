"""Seed the throwaway browser-test data folder (APP_DATA_DIR) with jobs in known states.

Run from the project root as `uv run python frontend/e2e/support/seed.py`; Playwright's webServer does
this before starting the test API. It builds rows through the same domain functions the app uses, so no
model (Ollama) is needed. Safety: refuses to run unless APP_DATA_DIR is set and is not the real data/."""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "src"))

from jobs.db import connect, insert_job, set_pipeline_fields, update_match_verdict, update_salary_verdict, update_sponsor_verdict  # noqa: E402
from jobs.extract import JobExtraction  # noqa: E402
from register.db import SponsorRecord, connect as connect_register, replace_all  # noqa: E402
from register.normalize import make_match_key  # noqa: E402
from services import documents as docs  # noqa: E402
from services.settings import Settings  # noqa: E402


def main() -> None:
    target = os.environ.get("APP_DATA_DIR")
    if not target:
        sys.exit("Refusing to seed: APP_DATA_DIR is not set (this would touch the real data/).")
    data = Path(target).resolve()
    if data == (root / "data").resolve():
        sys.exit("Refusing to seed the real data/ folder.")
    if data.exists():
        shutil.rmtree(data)
    data.mkdir(parents=True)
    s = Settings.from_env()

    reg = connect_register(s.sponsors_db)
    try:
        name = "Acme Widgets Limited"
        replace_all(reg, [SponsorRecord(name, None, make_match_key(name), "London", "", "A rating", "Skilled Worker", "2026-11-01")])
    finally:
        reg.close()

    conn = connect(s.jobs_db)
    try:
        def job(title, company, location, salary, *, sponsor, score, stage, url=None, source=None, text=None):
            ex = JobExtraction(job_title=title, company_name=company, is_agency_posting=False, location=location,
                               salary_raw=salary, employer_name_for_sponsor_check=company)
            jid = insert_job(conn, text or f"{title} at {company}. {location}. Build and run things. " * 3, ex, source=source, source_job_id=(f"seed:{title}" if source else None), apply_url=url)
            update_sponsor_verdict(conn, jid, status=sponsor, reason=f"Seeded: {sponsor}", matched_name=company if sponsor == "confirmed" else None,
                                   rating="A rating" if sponsor == "confirmed" else None, route="Skilled Worker" if sponsor == "confirmed" else None)
            update_salary_verdict(conn, jid, status="stated" if salary else None, reason=None, offered=None, threshold=None, soc_code=None, soc_job_type=None)
            if score is not None:
                update_match_verdict(conn, jid, score=score, verdict="strong_match" if score >= 70 else "weak_match",
                                     matched_skills=["Python", "FastAPI"], missing_skills=["Kubernetes"], reasoning="Seeded match explanation.")
            set_pipeline_fields(conn, jid, workflow_stage=stage, stage_error=None)
            return jid

        # 1 confirmed sponsor, with a saved posting link
        job("Senior Data Engineer", "Acme Widgets Limited", "London, UK", "£75,000", sponsor="confirmed", score=82, stage="READY_FOR_USER_REVIEW", url="https://example.com/jobs/1")
        # 2 not on the register: used for the override test
        job("ML Engineer", "Harbourlight Analytics Ltd", "Manchester, UK", None, sponsor="not_found", score=92, stage="READY_FOR_USER_REVIEW")
        # 3 digest import, approximate sponsor match: needs review
        job("Platform Engineer", "Brightwater Systems", "Leeds, UK", "£60,000 - £70,000", sponsor="fuzzy_match", score=64, stage="REVIEW_REQUIRED", url="https://example.com/jobs/3", source="digest")
        # 4 still being scored by the model
        job("Backend Developer", "Cobalt Labs Ltd", "Bristol, UK", None, sponsor="not_found", score=None, stage="SALARY_CHECKED")
        # 5 has generated documents (PDF + Word)
        jid5 = job("Data Scientist", "Delta Insight Ltd", "Edinburgh, UK", "£70,000", sponsor="not_found", score=77, stage="DOCUMENTS_GENERATED")
        # 6 and 7: mutated by the apply / discard tests
        job("Applied Test Role", "Echo Works Ltd", "Cardiff, UK", None, sponsor="not_found", score=70, stage="READY_FOR_USER_REVIEW")
        job("Discard Test Role", "Foxtrot Labs Ltd", "Glasgow, UK", None, sponsor="not_found", score=55, stage="READY_FOR_USER_REVIEW")
    finally:
        conn.close()

    out = s.generated_dir / "delta-insight-job5" / "abc123"
    out.mkdir(parents=True)
    dconn = docs._conn(s)
    try:
        with dconn:
            for kind, fname, payload in [
                ("resume_pdf", "resume.pdf", b"%PDF-1.4\n% seeded test resume\n"),
                ("resume_docx", "resume.docx", b"PK seeded"),
                ("cover_letter_pdf", "cover_letter.pdf", b"%PDF-1.4\n% seeded cover letter\n"),
            ]:
                (out / fname).write_bytes(payload)
                dconn.execute(
                    "INSERT INTO generated_documents (job_id, kind, input_hash, model, prompt_version, path, notes, created_at) VALUES (?,?,?,?,?,?,?,?)",
                    (jid5, kind, "abc123", "seed-model", "seed", str(out / fname), None, "2026-11-30T10:00:00+00:00"),
                )
    finally:
        dconn.close()
    print(f"seeded {data}")


if __name__ == "__main__":
    main()
