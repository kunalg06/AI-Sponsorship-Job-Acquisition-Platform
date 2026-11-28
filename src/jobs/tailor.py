"""Resume + cover letter tailoring, grounded in real GitHub evidence.

Only run this on jobs that already cleared the match-score threshold - it's
the expensive step (docs/v1-scope.md). Cached on hash(resume + JD) so
re-running against an unchanged resume/job pair doesn't regenerate.
"""

from __future__ import annotations

import hashlib
import sys
import traceback
from typing import NoReturn, Optional

import httpx
from google import genai

# `google.genai.errors` (the public re-export) covers the older
# `generate_content`-style client - confirmed live it does NOT cover
# `client.interactions.create()` (the "_gaos"/Interactions API this file
# actually calls): a real APIConnectionError from a TLS failure propagated
# straight through the `except genai_errors.APIError` below uncaught, since
# that's a same-named but unrelated class. interactions.create()'s real
# exceptions live in two separate hierarchies (verified via each class's
# __mro__, neither is a subclass of the other): `_gaos.lib.compat_errors`
# for connection/auth/rate-limit/status failures (GeminiNextGenAPIClientError
# is the common base), and `_gaos.errors` for a response the SDK received
# but couldn't unmarshal into the expected shape (ResponseValidationError).
from google.genai._gaos import errors as gaos_response_errors
from google.genai._gaos.lib import compat_errors as genai_errors
from pydantic import BaseModel, ValidationError

from llm_provider import LLMError, LLMProvider, get_provider
from resume.github_evidence import RepoEvidence

MODEL = "gemini-3.5-flash"  # legacy client= path only
PROMPT_VERSION = "tailor-v1"

# A tailored resume + cover letter is at most a couple thousand words: this
# caps a runaway/repetition-loop generation (observed in practice: a 750k+
# character single field) so it fails fast on a bounded response instead of
# streaming out an unbounded one that then fails JSON parsing anyway.
# presence_penalty would additionally discourage the repetition that causes
# that loop, but the live API rejects it for this model - confirmed live:
# "Unknown parameter 'presence_penalty' at 'generation_config'" (400) - even
# though the SDK's local GenerationConfigParam stub declares it as valid.
MAX_OUTPUT_TOKENS = 8192

_SYSTEM_INSTRUCTION = (
    "You tailor a candidate's resume and write a cover letter for a specific "
    "job posting. Ground every resume bullet in the candidate's real, "
    "verbatim resume and, where relevant, their real GitHub repositories "
    "(name the repo when a claim is backed by one). Never invent metrics, "
    "technologies, or projects the candidate hasn't actually done. If the "
    "job wants something the candidate's resume and repos don't support, "
    "list it under portfolio_gaps instead of fabricating experience. The "
    "tailored resume must be plain text and ATS-friendly: standard section "
    "headers, no tables or columns, no special characters beyond basic "
    "punctuation and bullet dashes. The cover letter should be 3-4 short "
    "paragraphs, specific to this company and role - not generic filler."
)


class TailoredApplication(BaseModel):
    tailored_resume: str
    cover_letter: str
    evidence_notes: list[str]
    portfolio_gaps: list[str]


def compute_tailor_hash(raw_resume_text: str, job_raw_text: str) -> str:
    combined = f"{raw_resume_text}\n---\n{job_raw_text}".encode("utf-8")
    return hashlib.sha256(combined).hexdigest()


def _build_input(
    job_raw_text: str,
    company_name: Optional[str],
    raw_resume_text: str,
    repos: list[RepoEvidence],
) -> str:
    if repos:
        repo_lines = "\n".join(
            f"- {r.name} ({r.language or 'unknown language'}, {r.stars} stars): "
            f"{r.description or 'no description'} - {r.url}"
            for r in repos
        )
    else:
        repo_lines = "(no public repos found)"

    return (
        "CANDIDATE'S FULL RESUME (verbatim - the source of truth for real experience):\n"
        f"{raw_resume_text}\n\n"
        "CANDIDATE'S REAL GITHUB REPOSITORIES (verify project claims against these):\n"
        f"{repo_lines}\n\n"
        f"TARGET COMPANY: {company_name or 'unknown - refer to them generically as the hiring company'}\n\n"
        "JOB POSTING:\n"
        f"{job_raw_text}\n"
    )


def _raise_tailoring_failure(exc: Exception) -> NoReturn:
    detail = str(exc).strip() or type(exc).__name__
    # Server-side diagnostic only: the Streamlit UI only ever sees `detail`
    # above via SystemExit, so the full original traceback would otherwise
    # be lost. Formats `exc` explicitly (not `traceback.print_exc()`'s ambient
    # sys.exc_info()) since the retry loop's final call happens after the
    # except block that caught it has already exited.
    try:
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
    except Exception:
        pass
    raise SystemExit(f"Tailoring generation failed: {detail}") from exc


def generate_tailored_application(
    job_raw_text: str,
    company_name: Optional[str],
    raw_resume_text: str,
    repos: list[RepoEvidence],
    *,
    client: Optional[genai.Client] = None,
    provider: Optional[LLMProvider] = None,
) -> TailoredApplication:
    if client is None:
        provider = provider or get_provider()
        try:
            return provider.generate_structured(
                system=_SYSTEM_INSTRUCTION,
                prompt=_build_input(job_raw_text, company_name, raw_resume_text, repos),
                schema=TailoredApplication,
                prompt_version=PROMPT_VERSION,
            ).parsed
        except LLMError as exc:
            raise SystemExit(f"Tailoring generation failed: {exc}") from exc
    validation_error: Optional[ValidationError] = None
    for attempt in range(2):
        try:
            interaction = client.interactions.create(
                model=MODEL,
                system_instruction=_SYSTEM_INSTRUCTION,
                input=_build_input(job_raw_text, company_name, raw_resume_text, repos),
                response_format={
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": TailoredApplication.model_json_schema(),
                },
                generation_config={"max_output_tokens": MAX_OUTPUT_TOKENS},
            )
            return TailoredApplication.model_validate_json(interaction.output_text)
        except ValidationError as exc:
            # A malformed/truncated JSON response (e.g. a repetition loop
            # that runs out the token cap mid-object) is usually a one-off
            # degenerate generation, not a systemic failure - worth one
            # retry before giving up.
            validation_error = exc
            continue
        except (
            genai_errors.GeminiNextGenAPIClientError,
            gaos_response_errors.ResponseValidationError,
            httpx.HTTPError,
            RuntimeError,  # covers the SDK's bare RuntimeError when no API credentials resolve
        ) as exc:
            _raise_tailoring_failure(exc)

    _raise_tailoring_failure(validation_error)


# --------------------------------------------------------------------------- fast path
# The original single call asked the model to write a whole plain-text resume, a cover letter and
# two lists - about 1,500 tokens out. On a local 6 GB GPU generation speed is the cost, so the
# fast path only asks for what a model is needed for: the cover letter. (The resume text is edited
# in place in the Word file, and the ATS text is read back from it.)

COVER_PROMPT_VERSION = "cover-v2"
COVER_MAX_TOKENS = 400
JOB_TEXT_CHARS = 2500

SHARED_SYSTEM = (
    "You help one job seeker tailor an application. Use only facts that appear in the candidate "
    "text you are given; never invent employers, numbers, technologies or qualifications. "
    "Follow the task at the end exactly and keep it short."
)


class CoverLetterOut(BaseModel):
    cover_letter: str


def job_block(job_raw_text: str, company_name: Optional[str]) -> str:
    """Identical for every call about one job, so Ollama can reuse its processed prompt prefix
    instead of reading the posting again."""
    text = " ".join(job_raw_text.split())[:JOB_TEXT_CHARS]
    return f"JOB POSTING (company: {company_name or 'not stated'}):\n{text}\n\n"


def generate_cover_letter(
    job_raw_text: str,
    company_name: Optional[str],
    candidate_summary: str,
    *,
    provider: Optional[LLMProvider] = None,
) -> str:
    provider = provider or get_provider()
    prompt = (
        job_block(job_raw_text, company_name)
        + f"CANDIDATE:\n{candidate_summary}\n\n"
        + "TASK: write the candidate's cover letter for this job. Maximum 170 words, three short "
        "paragraphs separated by a blank line, plain text. Name the company and the role, point to two or three real "
        "strengths from the candidate text that match the posting, close politely. No placeholders "
        "such as [Name], no headers, no address block. Sign off with the candidate's name."
    )
    try:
        result = provider.generate_structured(
            system=SHARED_SYSTEM, prompt=prompt, schema=CoverLetterOut,
            prompt_version=COVER_PROMPT_VERSION, max_tokens=COVER_MAX_TOKENS,
        ).parsed
    except LLMError as exc:
        raise SystemExit(f"Cover letter generation failed: {exc}") from exc
    return result.cover_letter.strip()
