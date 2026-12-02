"""Format-preserving DOCX resume tailoring.

Keeps the original .docx's exact structure (paragraph order/count, styles,
fonts, bold, spacing) - the LLM only proposes new wording for content
paragraphs (the summary, achievement/responsibility bullets). python-docx
never touches formatting; it only swaps the text inside existing runs, so
fonts/sizes/bold can never drift from the original.

Real documents are messier than their style names suggest - in the seed
resume, the same paragraph style is reused for both section headers and
bullets in places, so a style-name heuristic can't reliably tell "structural"
from "content" apart. The LLM classifies each paragraph instead (a judgment
call it's suited for); the mechanical text substitution stays deterministic.

Page length is enforced via a real, checkable proxy rather than a guess:
Word caches the last-known page/word/character count in docProps/app.xml
every time it saves a .docx. Nothing is added or removed here - only
reworded - so keeping each rewrite at or under its original paragraph's
character count is what keeps the tailored version at the same page count.
"""

from __future__ import annotations

import io
import os
import re
import sys
import traceback
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

import docx
import httpx
from google import genai

# See jobs.tailor's identical import for why: google.genai.errors (the
# public re-export) doesn't cover client.interactions.create()'s real
# exceptions - those live in _gaos.lib.compat_errors (connection/auth/
# rate-limit/status) and _gaos.errors (a response the SDK couldn't
# unmarshal), two separate hierarchies neither a subclass of the other.
from google.genai._gaos import errors as gaos_response_errors
from google.genai._gaos.lib import compat_errors as genai_errors
from pydantic import BaseModel, ValidationError

from jobs.atomic_fs import _fsync_directory
from jobs.grounding import merge_gaps, posting_terms, relevance, unsupported_claims
from jobs.tailor import SHARED_SYSTEM  # same system text as the cover letter call, so Ollama reuses the prompt prefix
from llm_provider import LLMError, LLMProvider, get_provider

MODEL = "gemini-3.5-flash"  # legacy client= path only
PROMPT_VERSION = "docx-edits-v1"


def _atomic_write_bytes(path: Path, data: bytes) -> None:
    """Write `data` to `path` atomically - mirrors `jobs.cli._atomic_write_text`'s
    design (same-directory pid+uuid tmp naming, fsync, `os.replace`, cleanup on
    failure) but for binary content, since `Document.save()` writes a zip
    container, not text. Implemented locally rather than imported from
    `jobs.cli`, which already imports this module - importing back would be
    circular.

    On POSIX, best-effort fsyncs the containing directory after a successful
    rename too (see `jobs.atomic_fs._fsync_directory`) - this never raises,
    so an exception from this function still always means the write itself
    didn't land, exactly as before.
    """
    tmp = path.parent / f"{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise
    _fsync_directory(path.parent)


@dataclass(frozen=True)
class SourceParagraph:
    index: int
    text: str
    is_bullet: bool = False
    section: str = ""  # the nearest ALL-CAPS heading above, e.g. "SUMMARY", "WORK EXPERIENCE"


def _is_heading(text: str) -> bool:
    head = text.split("\t")[0].strip()
    return 0 < len(head) <= 40 and head.isupper() and any(c.isalpha() for c in head)


def extract_paragraphs(docx_path: str | Path) -> list[SourceParagraph]:
    document = docx.Document(str(docx_path))
    out, section = [], ""
    for i, p in enumerate(document.paragraphs):
        text = p.text
        if not text.strip():
            continue
        if _is_heading(text):
            section = text.split("\t")[0].strip()
        ppr = p._p.pPr
        bullet = ppr is not None and ppr.numPr is not None
        out.append(SourceParagraph(index=i, text=text, is_bullet=bullet, section=section))
    return out


def get_cached_document_stats(docx_path: str | Path) -> Optional[dict]:
    """Word's own last-saved page/word/character counts, read straight from
    the docx's docProps/app.xml - a real signal, not an estimate. Returns
    None if the file was never saved by an app that writes these (rare)."""
    try:
        with zipfile.ZipFile(str(docx_path)) as archive:
            xml = archive.read("docProps/app.xml").decode("utf-8")
    except (KeyError, OSError):
        return None

    stats = {}
    for key in ("Pages", "Words", "Characters", "CharactersWithSpaces"):
        match = re.search(rf"<{key}>(\d+)</{key}>", xml)
        if match:
            stats[key.lower()] = int(match.group(1))
    return stats or None


class ParagraphEdit(BaseModel):
    index: int
    action: Literal["keep", "rewrite"]
    text: Optional[str] = None


class TailoredResumeEdits(BaseModel):
    edits: list[ParagraphEdit]


_SYSTEM_INSTRUCTION = (
    "You tailor a candidate's resume to a specific job posting by rewording "
    "SOME paragraphs, while others must stay byte-for-byte unchanged. You are "
    "given every non-empty paragraph in the original .docx, numbered by "
    "index, with its original character length. For each paragraph, decide:\n"
    "- 'keep': structural lines that must NEVER be touched - the candidate's "
    "name, contact info/tagline, section headings (SUMMARY, TECHNICAL "
    "SKILLS, WORK EXPERIENCE, EDUCATION, etc.), job title/company/date "
    "header lines, project title lines, education and certification "
    "entries, GitHub/URL lines.\n"
    "- 'rewrite': content lines where wording can be tailored - the summary "
    "paragraph, and achievement/responsibility bullets under a role or "
    "project.\n"
    "Rules for every 'rewrite': keep the same real facts and metrics (never "
    "invent a number, technology, or achievement not already present "
    "somewhere in the resume); emphasize what's relevant to this job; and "
    "critically, keep the new text AT OR UNDER the original paragraph's "
    "character count - the document layout is fixed and must stay within "
    "its original page count, so a longer replacement will overflow the "
    "page. When in doubt, prefer 'keep' - don't reword something you're not "
    "confident is content rather than structure. Return an edit for every "
    "paragraph index given, even the ones you keep."
)


def _build_input(paragraphs: list[SourceParagraph], job_raw_text: str, company_name: Optional[str]) -> str:
    lines = [f"[{p.index}] ({len(p.text)} chars) {p.text}" for p in paragraphs]
    return (
        "ORIGINAL RESUME PARAGRAPHS:\n"
        + "\n".join(lines)
        + f"\n\nTARGET COMPANY: {company_name or 'unknown'}\n\nJOB POSTING:\n{job_raw_text}\n"
    )


def generate_paragraph_edits(
    paragraphs: list[SourceParagraph],
    job_raw_text: str,
    company_name: Optional[str],
    *,
    client: Optional[genai.Client] = None,
    provider: Optional[LLMProvider] = None,
) -> dict[int, str]:
    """Returns {paragraph_index: new_text} only for paragraphs marked 'rewrite'."""
    if client is None:
        provider = provider or get_provider()
        try:
            result = provider.generate_structured(
                system=_SYSTEM_INSTRUCTION,
                prompt=_build_input(paragraphs, job_raw_text, company_name),
                schema=TailoredResumeEdits,
                prompt_version=PROMPT_VERSION,
            ).parsed
        except LLMError as exc:
            raise SystemExit(f"Resume paragraph tailoring failed: {exc}") from exc
        return {e.index: e.text for e in result.edits if e.action == "rewrite" and e.text}
    try:
        interaction = client.interactions.create(
            model=MODEL,
            system_instruction=_SYSTEM_INSTRUCTION,
            input=_build_input(paragraphs, job_raw_text, company_name),
            response_format={
                "type": "text",
                "mime_type": "application/json",
                "schema": TailoredResumeEdits.model_json_schema(),
            },
        )
        result = TailoredResumeEdits.model_validate_json(interaction.output_text)
        return {edit.index: edit.text for edit in result.edits if edit.action == "rewrite" and edit.text}
    except (
        genai_errors.GeminiNextGenAPIClientError,
        gaos_response_errors.ResponseValidationError,
        httpx.HTTPError,
        ValidationError,
        RuntimeError,  # covers the SDK's bare RuntimeError when no API credentials resolve
    ) as exc:
        detail = str(exc).strip() or type(exc).__name__
        # Server-side diagnostic only: the Streamlit UI only ever sees `detail`
        # above via SystemExit, so the full original traceback would otherwise
        # be lost. Never let this diagnostic itself break the SystemExit
        # contract callers rely on.
        try:
            traceback.print_exc(file=sys.stderr)
        except Exception:
            pass
        raise SystemExit(f"Resume paragraph tailoring failed: {detail}") from exc


def _set_paragraph_text_preserving_format(paragraph, new_text: str) -> None:
    """Replace a paragraph's visible text while keeping its exact formatting.

    Reuses the first run's properties (font, size, bold, color) for the new
    text rather than creating a fresh run with default styling, and blanks
    any extra runs. Known limitation: a rewritten paragraph collapses to one
    run's formatting, so mid-paragraph emphasis (e.g. a bolded product name
    inside an otherwise plain bullet) isn't reapplied to the new wording.
    """
    if not paragraph.runs:
        paragraph.add_run(new_text)
        return
    paragraph.runs[0].text = new_text
    for run in paragraph.runs[1:]:
        run.text = ""


def build_tailored_docx(source_path: str | Path, rewritten: dict[int, str], out_path: str | Path) -> None:
    """Apply rewritten paragraph text onto a fresh copy of the source .docx -
    the original file on disk is never modified."""
    document = docx.Document(str(source_path))
    for i, paragraph in enumerate(document.paragraphs):
        if i in rewritten:
            _set_paragraph_text_preserving_format(paragraph, rewritten[i])
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    document.save(buffer)
    _atomic_write_bytes(out_path, buffer.getvalue())


def estimate_page_risk(source_path: str | Path, rewritten: dict[int, str]) -> Optional[str]:
    """A grounded (not guessed) length-overflow check: Word's own cached
    chars-per-page ratio from the original, applied to the new total. Can't
    render the .docx to check pages directly, so this says what it can
    verify and stays quiet rather than claiming false precision."""
    stats = get_cached_document_stats(source_path)
    if not stats or not stats.get("pages") or not stats.get("characterswithspaces"):
        return None

    original_chars = stats["characterswithspaces"]
    pages = stats["pages"]

    paragraphs = extract_paragraphs(source_path)
    new_total = sum(len(rewritten.get(p.index, p.text)) for p in paragraphs)
    original_total = sum(len(p.text) for p in paragraphs)
    delta = new_total - original_total

    projected_chars = original_chars + delta
    chars_per_page = original_chars / pages
    projected_pages = projected_chars / chars_per_page

    if projected_pages > pages + 0.15:
        return (
            f"Tailored resume text is {delta:+d} chars vs the original "
            f"({original_total} -> {new_total}) - may push past the original "
            f"{pages}-page length. Open it and check before sending."
        )
    return None


def write_plain_docx(text: str, out_path: str | Path) -> None:
    """A simple, cleanly-formatted .docx for content with no source template
    to preserve (the cover letter) - one paragraph per blank-line-separated
    block, using python-docx's default document style throughout."""
    document = docx.Document()
    for block in text.split("\n\n"):
        block = block.strip()
        if block:
            document.add_paragraph(block)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    buffer = io.BytesIO()
    document.save(buffer)
    _atomic_write_bytes(out_path, buffer.getvalue())


# --------------------------------------------------------------------------- fast path
# The original call asked for an edit for EVERY paragraph (including 'keep'), so the model wrote
# the whole resume back out. Python now picks the few paragraphs worth rewording and the model
# returns only the ones it changes, so the output is a few hundred tokens and a rewrite can never
# touch a heading, a job-title line or contact details.

TARGETED_PROMPT_VERSION = "docx-edits-v5"
MAX_REWRITE_CANDIDATES = 8
MIN_CANDIDATE_CHARS = 70
EDITS_MAX_TOKENS = 700


class Rewrite(BaseModel):
    index: int
    text: str


class TargetedEdits(BaseModel):
    rewrites: list[Rewrite]
    missing_skills: list[str]


def select_rewrite_candidates(
    paragraphs: list[SourceParagraph], posting_text: str | None = None
) -> list[SourceParagraph]:
    """Deterministic and structural: the summary paragraph(s) and the achievement bullets under
    experience / project sections, capped. Skills lists, contact lines, headings, job-title lines,
    education, certificates and URL lines are never offered to the model.

    Without a posting the first ones in document order are offered (most recent roles first). With a
    posting, the ones that already show the most of the posting's named skills are offered instead
    (ties keep document order), still returned in document order. The summary is always kept."""
    eligible = []
    for p in paragraphs:
        t = p.text.strip()
        if len(t) < MIN_CANDIDATE_CHARS or "http" in t.lower() or "@" in t:
            continue
        sec = p.section.upper()
        in_summary = any(k in sec for k in ("SUMMARY", "PROFILE", "OBJECTIVE")) and not p.is_bullet
        in_experience = p.is_bullet and any(k in sec for k in ("EXPERIENCE", "PROJECT", "EMPLOYMENT"))
        if in_summary or in_experience:
            eligible.append((p, in_summary))
    if not posting_text:
        return [p for p, _ in eligible[:MAX_REWRITE_CANDIDATES]]
    ranked = sorted(
        range(len(eligible)),
        key=lambda i: (not eligible[i][1], -relevance(eligible[i][0].text, posting_text), i),
    )
    keep = sorted(ranked[:MAX_REWRITE_CANDIDATES])
    return [eligible[i][0] for i in keep]


def _ask(provider, prompt: str, max_tokens: int) -> TargetedEdits:
    try:
        return provider.generate_structured(
            system=SHARED_SYSTEM, prompt=prompt, schema=TargetedEdits,
            prompt_version=TARGETED_PROMPT_VERSION, max_tokens=max_tokens,
        ).parsed
    except LLMError as exc:
        raise SystemExit(f"Resume tailoring failed: {exc}") from exc


def generate_targeted_edits(
    candidates: list[SourceParagraph],
    job_block_text: str,
    *,
    provider: Optional[LLMProvider] = None,
    support_text: Optional[str] = None,
    posting_text: Optional[str] = None,
) -> tuple[dict[int, str], list[str], list[str]]:
    """Returns ({index: new_text}, missing_skills, warnings).

    `support_text` is everything the candidate honestly has (the whole resume text). A rewrite that
    introduces a named skill or concept `support_text` does not show is never applied (see
    `jobs.grounding`), and the skills the posting asks for that `support_text` does not confirm by name
    become the `missing_skills` gap list, computed from the text; the model's own gaps are added only
    where they name nothing the vocabulary knows. Without `support_text`, only the offered paragraphs
    count as support.

    `posting_text` is the posting the skills are read from (default: `job_block_text`). The employer's
    own name is deliberately not removed from it: an employer that shares a skill's name (Cursor, Sentry,
    Snowflake) shows up as a visible gap the candidate can ignore, never as a hidden real one.

    A rewrite longer than its original is never applied (the layout is fixed, so a longer line would
    push the page count): it is sent back once with the exact overshoot, and dropped with a warning if
    it is still too long."""
    if not candidates:
        return {}, [], []
    provider = provider or get_provider()
    support = support_text if support_text is not None else " ".join(p.text for p in candidates)
    terms = posting_terms(posting_text if posting_text is not None else job_block_text, support)
    lines = "\n".join(
        f"[{p.index}] (limit {len(p.text)} chars; aim for {int(len(p.text) * 0.9)}) {p.text}" for p in candidates
    )
    keyword_guide = ""
    if terms.shown:
        keyword_guide += (
            "POSTING KEYWORDS THIS RESUME ALREADY SHOWS (use these exact words where a paragraph genuinely "
            f"describes that work): {', '.join(terms.shown)}.\n"
        )
    if terms.absent:
        keyword_guide += (
            "POSTING KEYWORDS THIS RESUME DOES NOT SHOW (never write them and never imply them, even "
            f"loosely): {', '.join(terms.absent)}.\n"
        )
    prompt = (
        job_block_text
        + keyword_guide
        + f"RESUME PARAGRAPHS THAT MAY BE REWORDED:\n{lines}\n\n"
        + "TASK: reword a paragraph only where you can truthfully use this job's own keywords. "
        "Return rewrites ONLY for paragraphs you change (leave the others out). Each new text must "
        "be SHORTER than its limit (aim for the figure given) and must not add any fact, tool or skill "
        "that is not already in that paragraph or in the keyword list above. Also list up to 5 skills "
        "the posting asks for that none of these paragraphs show (missing_skills), as short phrases."
    )
    result = _ask(provider, prompt, EDITS_MAX_TOKENS)
    by_index = {p.index: p for p in candidates}
    edits: dict[int, str] = {}
    too_long: dict[int, str] = {}
    warnings: list[str] = []
    rejected: set[int] = set()

    def _grounded(index: int, new_text: str) -> bool:
        claims = unsupported_claims(new_text, by_index[index].text, support)
        if claims:
            rejected.add(index)
            warnings.append(
                f"A rewrite of paragraph {index} would have claimed {', '.join(claims)}, which your CV does not show, "
                "so the original wording was kept."
            )
        return not claims

    seen: set[int] = set()
    for r in result.rewrites:
        original = by_index.get(r.index)
        if original is None or r.index in seen:
            continue
        seen.add(r.index)  # the first rewrite of a paragraph is the one considered
        new = " ".join(r.text.split())
        if not new or new == original.text.strip():
            continue
        if not _grounded(r.index, new):
            continue
        if len(new) > len(original.text):
            too_long[r.index] = new
        else:
            edits[r.index] = new

    if too_long:
        retry_lines = "\n".join(
            f"[{i}] limit {len(by_index[i].text)} chars; your draft was {len(t)} chars: {t}" for i, t in too_long.items()
        )
        retry = _ask(
            provider,
            job_block_text
            + f"Your rewrites were too long for a fixed-layout resume:\n{retry_lines}\n\n"
            "TASK: shorten each draft to under its limit, keeping the keywords and every fact. "
            "Return only these paragraphs. Set missing_skills to an empty list.",
            EDITS_MAX_TOKENS,
        )
        retried: set[int] = set()
        for r in retry.rewrites:
            original = by_index.get(r.index)
            new = " ".join(r.text.split())
            if original is None or r.index not in too_long or r.index in retried:
                continue
            retried.add(r.index)  # the first retry of a paragraph is the one considered
            if new and len(new) <= len(original.text):
                if _grounded(r.index, new):
                    edits[r.index] = new
                    too_long.pop(r.index)
        for i in too_long:
            if i in rejected:
                continue  # already told why: the shortened version claimed something the CV does not show
            warnings.append(f"A rewrite of paragraph {i} stayed longer than the original, so the original wording was kept.")
    # Gaps found in the text come first; the model's own list (which once called a skill the resume has a
    # "gap") only adds skills the vocabulary knows nothing about.
    model_gaps = [s.strip() for s in result.missing_skills if s.strip()]
    return edits, merge_gaps(terms.gaps, model_gaps, limit=5), warnings
