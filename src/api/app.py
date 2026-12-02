"""Local-only API. Run with `uv run python -m api` (binds 127.0.0.1)."""

from __future__ import annotations

from typing import Literal, Optional

import sqlite3

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import base64
import binascii

from fastapi.responses import FileResponse

from services import core, documents as doc_service, jobs as job_service, profile as profile_service
from jobs.extract import JobExtraction
from mcp_server.tools import NothingToUndo
from services.settings import Settings

# The Next.js dev server (Phase 3). Localhost only - no wildcard origins.
_ALLOWED_ORIGINS = ["http://localhost:3000", "http://127.0.0.1:3000"]


class SponsorCheckIn(BaseModel):
    employer_name: Optional[str] = Field(default=None, max_length=300)


class SalaryCheckIn(BaseModel):
    job_title: str = Field(min_length=1, max_length=300)
    salary_raw: Optional[str] = Field(default=None, max_length=300)


class IntakeIn(BaseModel):
    raw_text: str = Field(max_length=200_000)
    apply_url: Optional[str] = Field(default=None, max_length=2000)
    # Returned by a duplicate_review response; resubmitting it avoids a second LLM call.
    extraction: Optional[JobExtraction] = None
    confirm_new: bool = False


class DigestImportIn(BaseModel):
    filename: str = Field(max_length=300)
    content_base64: str = Field(max_length=30_000_000)


class OutreachIn(BaseModel):
    channel: Literal["linkedin_note", "email"]
    contact_name: str = Field(min_length=1, max_length=200)
    contact_title: Optional[str] = Field(default=None, max_length=200)
    contact_email: Optional[str] = Field(default=None, max_length=200)
    contact_linkedin_url: Optional[str] = Field(default=None, max_length=500)
    purpose: Optional[str] = Field(default=None, max_length=1000)


class GenerateIn(BaseModel):
    force: bool = False


class MilestoneIn(BaseModel):
    status: Literal["pending", "in_progress", "done"]


class ResumeUploadIn(BaseModel):
    filename: str = Field(max_length=300)
    content_base64: str = Field(max_length=10_000_000)


class SponsorOverrideIn(BaseModel):
    kind: Literal["confirmed", "not_applicable", "clear"]
    note: Optional[str] = Field(default=None, max_length=500)


class ReminderIn(BaseModel):
    milestone: Literal[3, 7, 14]


class ApplicationActionIn(BaseModel):
    action: Literal["applied", "discarded", "undo"]


class JobDeleteIn(BaseModel):
    # For an applied job: the company name (or the job title when there is no company), typed by the user.
    confirm_text: Optional[str] = Field(default=None, max_length=1000)


def create_app(settings: Optional[Settings] = None) -> FastAPI:
    settings = settings or Settings.from_env()
    app = FastAPI(title="Sponsorship Job Platform (local)", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_ALLOWED_ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    @app.exception_handler(sqlite3.OperationalError)
    async def database_error(_: Request, exc: sqlite3.OperationalError) -> JSONResponse:
        """A locked database (another process holds a write lock past the busy timeout) is
        transient: say so, and tell the UI it can retry. Anything else is a real fault."""
        busy = "locked" in str(exc).lower() or "busy" in str(exc).lower()
        return JSONResponse(
            status_code=503 if busy else 500,
            content={"detail": {
                "message": "A database is busy. Close anything else using it and retry." if busy else "Database error.",
                "category": "database_busy" if busy else "database_error",
                "retryable": busy,
            }},
        )

    @app.get("/api/health")
    def health() -> dict:
        return core.health(settings)

    @app.get("/api/config")
    def config() -> dict:
        return core.public_config(settings)

    @app.get("/api/llm/status")
    def llm_status() -> dict:
        """Calling this again is the retry path when Ollama was unavailable."""
        return core.llm_status()

    @app.post("/api/sponsor/check")
    def sponsor_check(body: SponsorCheckIn) -> dict:
        return core.check_sponsor(settings, body.employer_name)

    @app.post("/api/salary/check")
    def salary_check(body: SalaryCheckIn) -> dict:
        return core.check_salary(body.job_title, body.salary_raw)

    @app.get("/api/applications")
    def applications(due_only: bool = Query(default=False)) -> list[dict]:
        return core.list_applications(settings, due_only)

    @app.get("/api/applications/recent")
    def applications_recent() -> list[dict]:
        return doc_service.recent_applications(settings)

    def _translate(exc: job_service.IntakeError) -> HTTPException:
        status = {
            "invalid_input": 422, "missing_dependency": 501, "llm_unavailable": 503,
            "missing_profile": 409, "length_exceeded": 502, "storage": 500,
            "confirmation_required": 409, "file_in_use": 409,
        }.get(exc.category, 400)
        return HTTPException(
            status_code=status,
            detail={"message": str(exc), "category": exc.category, "retryable": exc.retryable},
        )

    @app.get("/api/jobs")
    def jobs_list(limit: int = Query(default=100, ge=1, le=500)) -> list[dict]:
        return job_service.list_jobs(settings, limit)

    @app.get("/api/jobs/{job_id}")
    def jobs_detail(job_id: int) -> dict:
        detail = job_service.job_detail(settings, job_id)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"No job with id {job_id}")
        return detail

    @app.post("/api/jobs/intake")
    def jobs_intake(body: IntakeIn) -> dict:
        """Extract + store a pasted posting, then run sponsor/salary/match. A likely
        duplicate returns outcome=duplicate_review and stores nothing."""
        try:
            result = job_service.intake_text(
                settings, body.raw_text, apply_url=body.apply_url, extraction=body.extraction, confirm_new=body.confirm_new
            )
            if result["outcome"] == "created":
                result["job"] = job_service.run_pipeline(settings, result["job_id"])
            return result
        except job_service.IntakeError as exc:
            raise _translate(exc) from exc

    @app.get("/api/profile")
    def profile_get() -> dict:
        return profile_service.get_profile(settings)

    @app.post("/api/profile/resume")
    def profile_upload(body: ResumeUploadIn) -> dict:
        try:
            content = base64.b64decode(body.content_base64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=422, detail={"message": "The file could not be read.", "category": "invalid_input", "retryable": False})
        try:
            return profile_service.save_resume(settings, body.filename, content)
        except job_service.IntakeError as exc:
            raise _translate(exc)

    @app.post("/api/jobs/{job_id}/sponsor-override")
    def sponsor_override(job_id: int, body: SponsorOverrideIn) -> dict:
        try:
            return job_service.set_sponsor_override(settings, job_id, body.kind, body.note)
        except LookupError:
            raise HTTPException(status_code=404, detail={"message": "No such job", "category": "not_found", "retryable": False})
        except job_service.IntakeError as exc:
            raise _translate(exc)

    @app.post("/api/jobs/{job_id}/rerun")
    def jobs_rerun(job_id: int) -> dict:
        """Recompute sponsor, salary and match. This is the retry path for a failed stage."""
        try:
            return job_service.run_pipeline(settings, job_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/jobs/import")
    def jobs_import(body: DigestImportIn) -> dict:
        try:
            content = base64.b64decode(body.content_base64, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(status_code=422, detail={"message": "File content was not valid base64.", "category": "invalid_input", "retryable": False}) from exc
        try:
            return job_service.import_digest(settings, body.filename, content)
        except job_service.IntakeError as exc:
            raise _translate(exc) from exc

    @app.post("/api/jobs/{job_id}/delete")
    def jobs_delete(job_id: int, body: JobDeleteIn) -> dict:
        """Permanently delete a job and everything attached to it. Web app only: not an MCP tool."""
        try:
            return doc_service.delete_job_application(settings, job_id, body.confirm_text)
        except doc_service.JobNotFound as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except job_service.IntakeError as exc:
            raise _translate(exc) from exc

    @app.post("/api/applications/{job_id}/action")
    def application_action(job_id: int, body: ApplicationActionIn) -> dict:
        try:
            return doc_service.set_application_status(settings, job_id, body.action)
        except NothingToUndo as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/reminders")
    def reminders() -> list[dict]:
        return doc_service.list_reminders(settings)

    @app.post("/api/applications/{job_id}/reminders/complete")
    def reminder_complete(job_id: int, body: ReminderIn) -> dict:
        try:
            return doc_service.complete_reminder(settings, job_id, body.milestone)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/jobs/{job_id}/documents")
    def documents_generate(job_id: int, body: GenerateIn) -> dict:
        """Tailored resume, ATS text and cover letter. Cached when inputs are unchanged."""
        try:
            return doc_service.generate_documents(settings, job_id, force=body.force)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except job_service.IntakeError as exc:
            raise _translate(exc) from exc

    @app.get("/api/jobs/{job_id}/documents")
    def documents_history(job_id: int) -> list[dict]:
        return doc_service.list_documents(settings, job_id)

    @app.get("/api/documents/{doc_id}/download")
    def documents_download(doc_id: int) -> FileResponse:
        path = doc_service.document_file(settings, doc_id)
        if path is None:
            raise HTTPException(status_code=404, detail="Document not found or file is missing.")
        return FileResponse(path, filename=path.name)

    @app.post("/api/jobs/{job_id}/outreach")
    def outreach_draft(job_id: int, body: OutreachIn) -> dict:
        try:
            return doc_service.draft_outreach(settings, job_id, **body.model_dump())
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except job_service.IntakeError as exc:
            raise _translate(exc) from exc

    @app.get("/api/jobs/{job_id}/outreach")
    def outreach_list(job_id: int) -> list[dict]:
        try:
            return doc_service.list_outreach(settings, job_id)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.post("/api/roadmap/milestones/{milestone_id}")
    def milestone_update(milestone_id: int, body: MilestoneIn) -> dict:
        try:
            return doc_service.set_milestone_status(settings, milestone_id, body.status)
        except LookupError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/roadmap")
    def roadmap() -> dict:
        return core.get_roadmap(settings)

    return app
