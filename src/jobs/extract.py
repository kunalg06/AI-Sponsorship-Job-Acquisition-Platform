"""LLM-based structured extraction from a pasted job posting.

Job postings have no fixed layout (unlike the sponsor register CSV), so
field extraction goes through Gemini rather than regex/heuristics.
"""

from __future__ import annotations

import re
from typing import Optional

from google import genai
from pydantic import BaseModel

from llm_errors import GEMINI_CALL_EXCEPTIONS, raise_llm_call_failure
from llm_provider import LLMError, LLMProvider, get_provider

MODEL = "gemini-3.5-flash"

_SYSTEM_INSTRUCTION = (
    "You extract structured fields from a UK job posting pasted by a job seeker. "
    "The posting may be from a direct employer or a recruitment agency posting on "
    "behalf of a client. Distinguish the two carefully: many UK postings are placed "
    "by an agency and deliberately omit or redact the actual employer's name. "
    "Only fill employer_name_for_sponsor_check when you are confident it names the "
    "actual entity that would employ the candidate (i.e. who would need to hold "
    "Skilled Worker sponsorship) - leave it null if only an agency/recruiter is named "
    "and no client is identified. Extract only what is actually stated in the "
    "posting; do not guess or invent values. salary_raw is the pay exactly as the "
    "posting words it (any currency, any period, e.g. '£55,000 - £65,000', "
    "'$120k', 'EUR 70.000 per year', '£400 per day'); leave it null when the "
    "posting gives no pay figure at all."
)


class JobExtraction(BaseModel):
    job_title: str
    company_name: Optional[str] = None
    is_agency_posting: bool
    agency_name: Optional[str] = None
    client_name: Optional[str] = None
    recruiter_name: Optional[str] = None
    recruiter_contact: Optional[str] = None
    location: Optional[str] = None
    salary_raw: Optional[str] = None
    employer_name_for_sponsor_check: Optional[str] = None


PROMPT_VERSION = "extract-v3"

# Words that only ever appear in "the employer isn't named" placeholders. A value
# counts as a placeholder only if EVERY word is in this set, so a real company
# such as "Confidential Cloud Ltd" is kept.
_PLACEHOLDER_WORDS = frozenset(
    "name names client employer company the a is are confidential undisclosed redacted anonymous "
    "unnamed unknown withheld not disclosed stated specified named provided given available n/a na none "
    "tbc tbd".split()
)


def _is_placeholder(value: Optional[str]) -> bool:
    tokens = re.findall(r"[a-z/]+", (value or "").lower())
    return bool(tokens) and all(t in _PLACEHOLDER_WORDS for t in tokens)


def sanitize_extraction(extraction: JobExtraction) -> JobExtraction:
    """Deterministic guard on the LLM output. A model asked to fill a required
    string field will fill it with *something* ("name confidential"); an
    employer that was never stated must stay unset so the sponsor check returns
    CANNOT_VERIFY instead of looking up a placeholder. Also refuses to treat the
    recruitment agency as the employer."""
    updates: dict = {}
    for field in ("company_name", "client_name", "employer_name_for_sponsor_check"):
        if _is_placeholder(getattr(extraction, field)):
            updates[field] = None
    employer = updates.get("employer_name_for_sponsor_check", extraction.employer_name_for_sponsor_check)
    agency = extraction.agency_name
    if (
        extraction.is_agency_posting
        and employer
        and agency
        and employer.strip().lower() == agency.strip().lower()
    ):
        updates["employer_name_for_sponsor_check"] = None
    return extraction.model_copy(update=updates) if updates else extraction


def extract_job(
    raw_text: str,
    *,
    client: Optional[genai.Client] = None,
    provider: Optional[LLMProvider] = None,
) -> JobExtraction:
    """Extract structured fields from a raw pasted job posting.

    Default path is the configured local provider (Ollama). Passing a legacy
    Gemini `client` keeps the old path working unchanged. Provider failures
    surface as `SystemExit` (this codebase's UI-facing convention)."""
    if client is None:
        provider = provider or get_provider()
        try:
            result = provider.generate_structured(
                system=_SYSTEM_INSTRUCTION,
                prompt=raw_text,
                schema=JobExtraction,
                prompt_version=PROMPT_VERSION,
            )
            return sanitize_extraction(result.parsed)
        except LLMError as exc:
            raise SystemExit(f"Job extraction failed: {exc}") from exc
    try:
        interaction = client.interactions.create(
            model=MODEL,
            system_instruction=_SYSTEM_INSTRUCTION,
            input=raw_text,
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": JobExtraction.model_json_schema(),
            },
        )
        return JobExtraction.model_validate_json(interaction.output_text)
    except GEMINI_CALL_EXCEPTIONS as exc:
        raise_llm_call_failure("Job extraction failed", exc)
