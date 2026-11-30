"""Seed the throwaway browser-test data folder (APP_DATA_DIR) with jobs in known states.

Run from the project root as `uv run python frontend/e2e/support/seed.py`; Playwright's webServer does
this before starting the test API. It builds rows through the same domain functions the app uses, so no
model (Ollama) is needed. Safety: refuses to run unless APP_DATA_DIR is set and is not the real data/."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(root / "src"))

from datetime import datetime, timedelta, timezone  # noqa: E402

from jobs.db import connect, insert_job, mark_applied, set_pipeline_fields, update_match_verdict, update_salary_verdict, update_sponsor_verdict  # noqa: E402
from jobs.extract import JobExtraction  # noqa: E402
from register.db import SponsorRecord, connect as connect_register, replace_all  # noqa: E402
from register.normalize import make_match_key  # noqa: E402
from roadmap import db as roadmap_db  # noqa: E402
from services import documents as docs  # noqa: E402
from services.settings import Settings  # noqa: E402


def main() -> None:
    seed = json.loads((Path(__file__).parent / "seed-data.json").read_text(encoding="utf-8"))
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

        # Jobs live in seed-data.json, which the specs import too, so titles/scores/totals are never retyped.
        # The comment on each says which test mutates or depends on it.
        D = seed["jobs"]
        def make(key):
            d = D[key]
            return job(d["title"], d["company"], d["location"], d["salary"], sponsor=d["sponsor"], score=d["score"],
                       stage=d["stage"], url=d.get("url"), source=d.get("source"))

        make("senior")    # confirmed sponsor with a saved posting link
        make("ml")        # not on the register: the sponsorship-override test
        make("platform")  # digest import, approximate sponsor match: needs review
        make("scoring")   # still being scored by the model
        jid5 = make("docs")  # has generated documents (PDF + Word)
        make("apply")     # mutated by the "I applied" test
        make("discard")   # mutated by the Discard test
        make("genflow")   # the Generate documents test (it uploads a CV first, so it runs after the profile tests)
        jid8 = make("followup")  # applied five days ago: a day 3 follow-up is due (the follow-up test completes it)
        mark_applied(conn, jid8)
        with conn:
            conn.execute("UPDATE jobs SET applied_at = ? WHERE id = ?", ((datetime.now(timezone.utc) - timedelta(days=5)).isoformat(), jid8))
        jid9 = make("shipped")  # applied just now, with files: shown under "Recently applied"
        mark_applied(conn, jid9)
    finally:
        conn.close()

    dconn = docs._conn(s)
    try:
        def add_docs(job_id, folder_name, files):
            out = s.generated_dir / folder_name / "abc123"
            out.mkdir(parents=True)
            with dconn:
                for kind, fname, payload in files:
                    (out / fname).write_bytes(payload)
                    dconn.execute(
                        "INSERT INTO generated_documents (job_id, kind, input_hash, model, prompt_version, path, notes, created_at) VALUES (?,?,?,?,?,?,?,?)",
                        (job_id, kind, "abc123", "seed-model", "seed", str(out / fname), None, "2026-11-30T10:00:00+00:00"),
                    )

        add_docs(jid5, "delta-insight-job5", [
            ("resume_pdf", "resume.pdf", b"%PDF-1.4\n% seeded test resume\n"),
            ("resume_docx", "resume.docx", b"PK seeded"),
            ("cover_letter_pdf", "cover_letter.pdf", b"%PDF-1.4\n% seeded cover letter\n"),
        ])
        add_docs(jid9, "hotel-systems-job9", [
            ("resume_pdf", "resume.pdf", b"%PDF-1.4\n% shipped resume\n"),
            ("cover_letter_pdf", "cover_letter.pdf", b"%PDF-1.4\n% shipped cover letter\n"),
        ])
    finally:
        dconn.close()

    rconn = roadmap_db.connect(s.roadmap_db)
    try:
        roadmap_db.create_goal(rconn, seed["roadmap"]["goal"], seed["roadmap"]["target"])
        months = ["Dec 2026", "Jan 2027", "Feb 2027"]
        for order, (month, title) in enumerate(zip(months, seed["roadmap"]["milestones"])):
            roadmap_db.insert_milestone(rconn, month, title, order)
    finally:
        rconn.close()
    print(f"seeded {data}")


if __name__ == "__main__":
    main()
