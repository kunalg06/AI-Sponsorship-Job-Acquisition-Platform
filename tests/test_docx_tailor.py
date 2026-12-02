from unittest.mock import MagicMock

import docx
import httpx
import pytest
from google.genai import errors as public_genai_errors  # the OLD/unrelated hierarchy - see below
from google.genai._gaos import errors as gaos_response_errors
from google.genai._gaos.lib import compat_errors as genai_errors

import jobs.docx_tailor as docx_tailor_module
from jobs.docx_tailor import (
    MAX_REWRITE_CANDIDATES,
    MODEL,
    Rewrite,
    SourceParagraph,
    TailoredResumeEdits,
    TargetedEdits,
    _atomic_write_bytes,
    build_tailored_docx,
    estimate_page_risk,
    extract_paragraphs,
    generate_paragraph_edits,
    generate_targeted_edits,
    get_cached_document_stats,
    select_rewrite_candidates,
    write_plain_docx,
)
from llm_provider import StructuredResult


def _make_resume_docx(path):
    document = docx.Document()

    name = document.add_paragraph()
    run = name.add_run("JANE DOE")
    run.bold = True
    run.font.size = docx.shared.Pt(16)

    document.add_paragraph("SUMMARY")

    summary = document.add_paragraph()
    summary.add_run(
        "Software engineer with 5 years building backend systems in Python and Go."
    )

    document.add_paragraph("WORK EXPERIENCE")

    header = document.add_paragraph()
    header_run = header.add_run("Senior Engineer - Acme Corp\tJan 2020 - Present")
    header_run.bold = True

    bullet = document.add_paragraph()
    bullet_run = bullet.add_run("Built and maintained REST APIs serving 1M+ requests/day.")
    bullet_run.font.size = docx.shared.Pt(11)

    document.add_paragraph("GitHub: https://github.com/janedoe")

    document.save(str(path))
    return document


def test_extract_paragraphs_skips_empty_and_keeps_index(tmp_path):
    docx_path = tmp_path / "resume.docx"
    _make_resume_docx(docx_path)

    paragraphs = extract_paragraphs(docx_path)

    assert all(isinstance(p, SourceParagraph) for p in paragraphs)
    assert any(p.text == "JANE DOE" for p in paragraphs)
    assert any("Built and maintained REST APIs" in p.text for p in paragraphs)
    # No blank paragraphs slipped through.
    assert all(p.text.strip() for p in paragraphs)


def test_get_cached_document_stats_parses_real_values(tmp_path):
    docx_path = tmp_path / "resume.docx"
    _make_resume_docx(docx_path)
    # python-docx's blank template ships its own docProps/app.xml (Pages: 1,
    # zeroed word/char counts until Word re-saves it) - confirms the parser
    # reads the real file rather than a hardcoded shape.
    stats = get_cached_document_stats(docx_path)
    assert stats is not None
    assert stats["pages"] == 1


def test_get_cached_document_stats_returns_none_when_file_has_no_app_xml(tmp_path):
    # A .docx-like zip missing docProps/app.xml entirely (e.g. produced by a
    # non-Word tool) must fail gracefully, not raise.
    import zipfile

    bogus_path = tmp_path / "not-quite-a-docx.docx"
    with zipfile.ZipFile(bogus_path, "w") as archive:
        archive.writestr("word/document.xml", "<document/>")

    assert get_cached_document_stats(bogus_path) is None


def test_generate_paragraph_edits_filters_to_rewrite_only():
    expected = TailoredResumeEdits(
        edits=[
            {"index": 0, "action": "keep", "text": None},
            {"index": 1, "action": "rewrite", "text": "Backend engineer specializing in high-throughput Python services."},
        ]
    )
    fake_response = MagicMock(output_text=expected.model_dump_json())
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_response

    paragraphs = [SourceParagraph(index=0, text="JANE DOE"), SourceParagraph(index=1, text="Software engineer...")]
    result = generate_paragraph_edits(paragraphs, "job posting text", "Acme Corp", client=fake_client)

    assert result == {1: "Backend engineer specializing in high-throughput Python services."}
    _, kwargs = fake_client.interactions.create.call_args
    assert kwargs["model"] == MODEL
    assert "job posting text" in kwargs["input"]
    assert "[0] (8 chars) JANE DOE" in kwargs["input"]


def test_generate_paragraph_edits_raises_system_exit_on_api_error():
    fake_client = MagicMock()
    response = httpx.Response(500, request=httpx.Request("POST", "https://example.com"))
    original = genai_errors.APIStatusError("Internal error", response=response, body=None)
    fake_client.interactions.create.side_effect = original
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed") as exc_info:
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)
    assert "Internal error" in str(exc_info.value)
    assert exc_info.value.__cause__ is original


def test_generate_paragraph_edits_raises_system_exit_on_connection_error():
    # Reproduces the real failure that exposed this whole hierarchy mismatch
    # (see jobs.tailor's identical test for the full story): a live TLS/
    # connect failure raises compat_errors.APIConnectionError, which the old
    # `except genai_errors.APIError` (google.genai.errors - an unrelated,
    # same-named class) did not catch.
    fake_client = MagicMock()
    original = genai_errors.APIConnectionError(
        message="Connection refused", request=httpx.Request("POST", "https://example.com")
    )
    fake_client.interactions.create.side_effect = original
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed") as exc_info:
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)
    assert "Connection refused" in str(exc_info.value)
    assert exc_info.value.__cause__ is original


def test_generate_paragraph_edits_does_not_catch_the_unrelated_public_errors_hierarchy():
    fake_client = MagicMock()
    original = public_genai_errors.APIError(500, {"message": "Internal error", "status": "INTERNAL"})
    fake_client.interactions.create.side_effect = original
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(type(original)):
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)


def test_generate_paragraph_edits_raises_system_exit_on_network_error():
    fake_client = MagicMock()
    original = httpx.ConnectError("Connection refused")
    fake_client.interactions.create.side_effect = original
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed") as exc_info:
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)
    assert "Connection refused" in str(exc_info.value)
    assert exc_info.value.__cause__ is original


def test_generate_paragraph_edits_raises_system_exit_on_missing_credentials():
    fake_client = MagicMock()
    original = RuntimeError("Could not resolve API token from the environment")
    fake_client.interactions.create.side_effect = original
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed") as exc_info:
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)
    assert "Could not resolve API token" in str(exc_info.value)
    assert exc_info.value.__cause__ is original


def test_generate_paragraph_edits_raises_system_exit_on_response_validation_error():
    fake_client = MagicMock()
    response = httpx.Response(200, request=httpx.Request("POST", "https://example.com"))
    original = gaos_response_errors.ResponseValidationError(
        "Failed to parse response as JSON.", response, ValueError("not JSON")
    )
    fake_client.interactions.create.side_effect = original
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed") as exc_info:
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)
    assert "Failed to parse response as JSON" in str(exc_info.value)
    assert exc_info.value.__cause__ is original


def test_generate_paragraph_edits_raises_system_exit_on_malformed_response():
    fake_response = MagicMock(output_text="{}")
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_response
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed") as exc_info:
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)
    assert "edits" in str(exc_info.value)


def test_generate_paragraph_edits_raises_system_exit_on_non_json_response():
    fake_response = MagicMock(output_text="not valid json at all")
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_response
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed"):
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)


def test_generate_paragraph_edits_raises_system_exit_with_type_name_when_error_message_is_empty():
    fake_client = MagicMock()
    fake_client.interactions.create.side_effect = httpx.HTTPError("")
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed: HTTPError"):
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)


def test_generate_paragraph_edits_does_not_catch_unrelated_exceptions():
    fake_client = MagicMock()
    fake_client.interactions.create.side_effect = KeyError("unexpected")
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(KeyError):
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)


def test_generate_paragraph_edits_prints_original_traceback_to_stderr(capsys):
    fake_client = MagicMock()
    fake_client.interactions.create.side_effect = httpx.ConnectError("Connection refused")
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed"):
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)

    captured = capsys.readouterr()
    assert "ConnectError" in captured.err
    assert "Connection refused" in captured.err
    # Confirms this is the real call-site traceback, not just a matching
    # exception type/message from anywhere.
    assert "generate_paragraph_edits" in captured.err
    assert captured.out == ""


def test_generate_paragraph_edits_prints_original_traceback_to_stderr_on_malformed_response(capsys):
    # The ValidationError here originates deeper in the try block (inside
    # model_validate_json), a structurally different path from a side_effect
    # raised at the mocked call site above.
    fake_response = MagicMock(output_text="{}")
    fake_client = MagicMock()
    fake_client.interactions.create.return_value = fake_response
    paragraphs = [SourceParagraph(index=0, text="JANE DOE")]

    with pytest.raises(SystemExit, match="Resume paragraph tailoring failed"):
        generate_paragraph_edits(paragraphs, "job text", "Acme Corp", client=fake_client)

    captured = capsys.readouterr()
    assert "ValidationError" in captured.err
    assert "generate_paragraph_edits" in captured.err
    assert captured.out == ""


def test_build_tailored_docx_preserves_formatting_and_changes_text(tmp_path):
    source = tmp_path / "resume.docx"
    _make_resume_docx(source)

    paragraphs = extract_paragraphs(source)
    summary_index = next(p.index for p in paragraphs if "Software engineer" in p.text)
    bullet_index = next(p.index for p in paragraphs if "REST APIs" in p.text)

    rewritten = {
        summary_index: "Backend engineer specializing in distributed systems and Python.",
        bullet_index: "Designed REST APIs handling 1M+ requests/day with 99.9% uptime.",
    }

    out_path = tmp_path / "out" / "tailored.docx"
    build_tailored_docx(source, rewritten, out_path)

    assert out_path.exists()
    result_doc = docx.Document(str(out_path))
    texts = [p.text for p in result_doc.paragraphs]
    assert "Backend engineer specializing in distributed systems and Python." in texts
    assert "Designed REST APIs handling 1M+ requests/day with 99.9% uptime." in texts

    # Formatting untouched: name still 16pt bold, bullet's run still 11pt.
    name_paragraph = result_doc.paragraphs[0]
    assert name_paragraph.runs[0].bold is True
    assert name_paragraph.runs[0].font.size == docx.shared.Pt(16)

    bullet_paragraph = next(p for p in result_doc.paragraphs if "Designed REST APIs" in p.text)
    assert bullet_paragraph.runs[0].font.size == docx.shared.Pt(11)

    # The original file on disk must be untouched.
    original_texts = [p.text for p in docx.Document(str(source)).paragraphs]
    assert "Software engineer with 5 years building backend systems in Python and Go." in original_texts


def test_build_tailored_docx_does_not_touch_unlisted_paragraphs(tmp_path):
    source = tmp_path / "resume.docx"
    _make_resume_docx(source)
    out_path = tmp_path / "tailored.docx"

    build_tailored_docx(source, {}, out_path)

    result_texts = [p.text for p in docx.Document(str(out_path)).paragraphs]
    original_texts = [p.text for p in docx.Document(str(source)).paragraphs]
    assert result_texts == original_texts


def test_estimate_page_risk_returns_none_without_cached_stats(tmp_path, monkeypatch):
    source = tmp_path / "resume.docx"
    _make_resume_docx(source)
    assert estimate_page_risk(source, {}) is None


def test_estimate_page_risk_flags_significant_growth(tmp_path, monkeypatch):
    source = tmp_path / "resume.docx"
    _make_resume_docx(source)

    monkeypatch.setattr(
        "jobs.docx_tailor.get_cached_document_stats",
        lambda path: {"pages": 1, "characterswithspaces": 200},
    )

    paragraphs = extract_paragraphs(source)
    bullet_index = next(p.index for p in paragraphs if "REST APIs" in p.text)
    # Replace a ~55-char bullet with a much longer one to force overflow.
    rewritten = {bullet_index: "x" * 400}

    warning = estimate_page_risk(source, rewritten)
    assert warning is not None
    assert "may push past" in warning


def test_estimate_page_risk_silent_when_within_budget(tmp_path, monkeypatch):
    source = tmp_path / "resume.docx"
    _make_resume_docx(source)

    monkeypatch.setattr(
        "jobs.docx_tailor.get_cached_document_stats",
        lambda path: {"pages": 2, "characterswithspaces": 5000},
    )

    paragraphs = extract_paragraphs(source)
    bullet_index = next(p.index for p in paragraphs if "REST APIs" in p.text)
    rewritten = {bullet_index: "Shorter bullet."}

    assert estimate_page_risk(source, rewritten) is None


def test_write_plain_docx_creates_one_paragraph_per_block(tmp_path):
    out_path = tmp_path / "cover_letter.docx"
    text = "Dear Hiring Manager,\n\nI'm excited to apply.\n\nBest,\nJane"

    write_plain_docx(text, out_path)

    assert out_path.exists()
    paragraphs = [p.text for p in docx.Document(str(out_path)).paragraphs]
    assert "Dear Hiring Manager," in paragraphs
    assert "I'm excited to apply." in paragraphs


def test_atomic_write_bytes_writes_full_content_and_leaves_no_tmp_file(tmp_path):
    target = tmp_path / "file.docx"

    _atomic_write_bytes(target, b"fake docx bytes")

    assert target.read_bytes() == b"fake docx bytes"
    assert list(tmp_path.glob("*.tmp")) == []


def test_atomic_write_bytes_leaves_prior_content_intact_and_cleans_up_tmp_when_replace_fails(tmp_path, monkeypatch):
    target = tmp_path / "file.docx"
    target.write_bytes(b"original docx bytes")

    monkeypatch.setattr(docx_tailor_module.os, "replace", MagicMock(side_effect=OSError("simulated disk failure")))

    with pytest.raises(OSError, match="simulated disk failure"):
        _atomic_write_bytes(target, b"new bytes that must never land")

    assert target.read_bytes() == b"original docx bytes"
    assert list(tmp_path.glob("*.tmp")) == []


def test_atomic_write_bytes_fsyncs_the_directory_only_after_a_successful_replace(tmp_path, monkeypatch):
    # jobs.atomic_fs._fsync_directory itself is unit-tested in
    # test_atomic_fs.py - this only proves _atomic_write_bytes calls it with
    # the right directory, and only once the rename has actually succeeded.
    target = tmp_path / "file.docx"
    mock_fsync_directory = MagicMock()
    monkeypatch.setattr(docx_tailor_module, "_fsync_directory", mock_fsync_directory)

    _atomic_write_bytes(target, b"fake docx bytes")

    mock_fsync_directory.assert_called_once_with(tmp_path)
    assert target.read_bytes() == b"fake docx bytes"


def test_atomic_write_bytes_does_not_fsync_the_directory_when_replace_fails(tmp_path, monkeypatch):
    target = tmp_path / "file.docx"
    mock_fsync_directory = MagicMock()
    monkeypatch.setattr(docx_tailor_module, "_fsync_directory", mock_fsync_directory)
    monkeypatch.setattr(docx_tailor_module.os, "replace", MagicMock(side_effect=OSError("simulated disk failure")))

    with pytest.raises(OSError, match="simulated disk failure"):
        _atomic_write_bytes(target, b"fake docx bytes")

    mock_fsync_directory.assert_not_called()


def test_build_tailored_docx_leaves_no_partial_file_when_replace_fails(tmp_path, monkeypatch):
    source = tmp_path / "resume.docx"
    _make_resume_docx(source)
    out_path = tmp_path / "out" / "tailored.docx"

    monkeypatch.setattr(docx_tailor_module.os, "replace", MagicMock(side_effect=OSError("simulated disk failure")))

    with pytest.raises(OSError, match="simulated disk failure"):
        build_tailored_docx(source, {}, out_path)

    assert not out_path.exists()
    assert list((tmp_path / "out").glob("*.tmp")) == []


# --- targeted rewrites: the grounding guard, retry and gap list ------------------------------------
# Resume rewrites may use a posting's wording only for skills the resume already shows (jobs.grounding).

ORIGINAL = "Built RAG pipelines and tool-calling agents with FastAPI services for document search."
SUPPORT = ORIGINAL + " Python, LLM APIs, MCP servers, guardrails and evals for model outputs."


class _Provider:
    model = "m"

    def __init__(self, *answers):
        self.answers = list(answers)
        self.prompts = []

    def generate_structured(self, *, system, prompt, schema, prompt_version, max_tokens=None):
        self.prompts.append(prompt)
        return StructuredResult(parsed=self.answers.pop(0), provider="p", model="m", prompt_version=prompt_version)


def _edits(*pairs, missing=()):
    return TargetedEdits(rewrites=[Rewrite(index=i, text=t) for i, t in pairs], missing_skills=list(missing))


CAND = [
    SourceParagraph(index=4, text=ORIGINAL + " Also wrote the integration glue between services for a team."),
    SourceParagraph(index=5, text="Reviewed code and mentored two engineers on the platform team over a year."),
]
POSTING = "JOB POSTING (company: Acme):\nWe need n8n, webhooks, RAG, MCP and AI agents experience.\n\n"


def test_a_rewrite_that_claims_a_tool_the_resume_lacks_is_dropped_with_a_warning():
    claim = "Built RAG pipelines and AI agents with n8n webhooks for document search."
    p = _Provider(_edits((4, claim)))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {}
    assert "paragraph 4" in warnings[0] and "n8n" in warnings[0] and "webhooks" in warnings[0]
    assert "which your CV does not show" in warnings[0]
    assert len(p.prompts) == 1  # a rejected rewrite is not sent back for another try


def test_an_honest_rewording_with_the_postings_own_words_is_applied():
    honest = "Built RAG pipelines and AI agents (FastAPI) for document search; wrote service glue code."
    p = _Provider(_edits((4, honest)))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {4: honest} and warnings == []


def test_a_term_that_is_new_to_the_paragraph_but_shown_elsewhere_in_the_resume_is_applied():
    # the whole resume is the evidence, by decision: MCP is in SUPPORT though not in paragraph 4
    p = _Provider(_edits((4, "Built RAG pipelines and agents (FastAPI, MCP) for document search; wrote glue code.")))
    edits, _, _ = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert 4 in edits


def test_the_prompt_lists_what_is_shown_and_what_to_avoid_and_gives_a_budget():
    p = _Provider(_edits())
    generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    prompt = p.prompts[0]
    shows = prompt.split("ALREADY SHOWS")[1].split("\n")[0]
    avoids = prompt.split("DOES NOT SHOW")[1].split("\n")[0]
    assert "RAG" in shows and "MCP" in shows
    assert "AI agents" not in shows and "AI agents" not in avoids  # shown only loosely: neither promised nor forbidden
    assert "n8n" in avoids and "webhooks" in avoids and "RAG" not in avoids
    assert f"limit {len(CAND[0].text)} chars; aim for {int(len(CAND[0].text) * 0.9)}" in prompt


def test_the_gap_list_comes_from_the_text_and_never_hides_a_loosely_shown_skill():
    p = _Provider(_edits(missing=["LLM API integration", "Hybrid search implementation"]))
    _, gaps, _ = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    # what the posting names and the resume does not confirm by name; "agents" is only loose evidence for AI agents
    assert gaps == ["AI agents", "n8n", "webhooks"]


def test_the_models_gaps_are_added_when_they_name_nothing_the_vocabulary_knows():
    p = _Provider(_edits(missing=["Leadership", "Kubernetes", "n8n"]))
    _, gaps, _ = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert gaps == ["AI agents", "n8n", "webhooks", "Leadership"]  # Kubernetes is the vocabulary's to decide


def test_when_every_named_skill_is_shown_the_models_guess_about_those_skills_is_not_used():
    p = _Provider(_edits(missing=["RAG pipelines", "MCP integration"]))
    _, gaps, _ = generate_targeted_edits(CAND, "JOB\n\nWe need RAG and MCP.\n\n", provider=p, support_text=SUPPORT)
    assert gaps == []


def test_the_models_gap_list_is_the_fallback_when_nothing_checkable_is_named():
    p = _Provider(_edits(missing=["Stakeholder management"]))
    _, gaps, _ = generate_targeted_edits(CAND, "JOB\n\nBuild things.\n\n", provider=p, support_text=SUPPORT)
    assert gaps == ["Stakeholder management"]


def test_the_header_line_is_not_scanned_when_the_posting_text_is_given_and_an_employer_skill_name_is_a_visible_gap():
    block = "JOB POSTING (company: Cursor):\nshort\n\n"  # the prompt's header names the employer
    p = _Provider(_edits())
    _, gaps, _ = generate_targeted_edits(CAND, block, provider=p, support_text=SUPPORT, posting_text="We need n8n experience.")
    assert gaps == ["n8n"]  # the header's company name is not read as a skill
    p = _Provider(_edits())
    _, gaps, _ = generate_targeted_edits(CAND, block, provider=p, support_text=SUPPORT, posting_text="Cursor is hiring. We need n8n.")
    assert gaps == ["Cursor", "n8n"]  # the posting itself names Cursor: shown, not hidden (equal counts in name order)


def test_skills_are_read_from_the_whole_posting_not_the_part_the_prompt_shows():
    p = _Provider(_edits())
    _, gaps, _ = generate_targeted_edits(
        CAND, "JOB\n\nshort\n\n", provider=p, support_text=SUPPORT, posting_text="short " + "x " * 3000 + "We need n8n."
    )
    assert gaps == ["n8n"]


def test_without_a_support_text_only_the_offered_paragraphs_count_as_evidence():
    p = _Provider(_edits((4, "Built RAG pipelines and agents with Docker for document search; wrote glue code.")))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p)
    assert edits == {} and "Docker" in warnings[0]


def test_a_shortened_retry_that_adds_a_claim_is_not_applied_and_is_not_also_called_too_long():
    too_long = ORIGINAL + " Also wrote the integration glue between services for a team. Extra words appended here."
    p = _Provider(_edits((4, too_long)), _edits((4, "Built RAG pipelines and agents with n8n for document search.")))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {}
    assert len(warnings) == 1 and "n8n" in warnings[0]  # the reason, not also a false "stayed longer"


def test_a_retry_that_is_still_too_long_gets_the_too_long_warning():
    too_long = ORIGINAL + " Also wrote the integration glue between services for a team. Extra words appended here."
    p = _Provider(_edits((4, too_long)), _edits((4, too_long)))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {} and len(warnings) == 1 and "stayed longer" in warnings[0]


def test_only_the_first_rewrite_of_a_paragraph_is_considered():
    honest = "Built RAG pipelines and AI agents (FastAPI) for document search; wrote service glue code."
    claim = "Built RAG pipelines and AI agents with n8n webhooks for document search."
    p = _Provider(_edits((4, honest), (4, claim)))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {4: honest} and warnings == []  # no "kept the original" warning beside an applied edit


def test_a_no_op_first_rewrite_still_uses_up_the_paragraph():
    p = _Provider(_edits((4, CAND[0].text), (4, "Built RAG pipelines and AI agents with n8n for document search.")))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {} and warnings == []  # the second rewrite of paragraph 4 is not considered


def test_only_the_first_retry_of_a_paragraph_is_considered():
    too_long = ORIGINAL + " Also wrote the integration glue between services for a team. Extra words appended here."
    still_long = too_long + " and more"
    short = "Built RAG pipelines and AI agents for document search."
    p = _Provider(_edits((4, too_long)), _edits((4, still_long), (4, short)))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {} and len(warnings) == 1 and "stayed longer" in warnings[0]


# --- which bullets are offered ----------------------------------------------------------------


def _bullet(i, text):
    return SourceParagraph(index=i, text=text.ljust(80, "."), section="EXPERIENCE", is_bullet=True)


def test_with_a_posting_the_bullets_that_show_its_skills_are_offered_in_document_order():
    filler = [_bullet(i, f"Handled routine office task number {i} for the team") for i in range(1, 11)]
    relevant = _bullet(20, "Built RAG pipelines and tool-calling agents for document search")
    summary = SourceParagraph(index=0, text="Engineer with a track record of delivery.".ljust(80, "."), section="SUMMARY")
    paras = [summary, *filler, relevant]
    posting = "We need RAG and AI agents experience."
    offered = [p.index for p in select_rewrite_candidates(paras, posting)]
    assert len(offered) == MAX_REWRITE_CANDIDATES
    assert 20 in offered and 0 in offered  # the relevant bullet is pulled in, the summary stays
    assert offered == sorted(offered)
    assert 20 not in [p.index for p in select_rewrite_candidates(paras)]  # without a posting: first N only


def test_a_posting_that_names_nothing_checkable_offers_the_summary_and_the_first_bullets():
    filler = [_bullet(i, f"Handled routine office task number {i} for the team") for i in range(1, 12)]
    summary = SourceParagraph(index=0, text="Engineer with a track record of delivery.".ljust(80, "."), section="SUMMARY")
    offered = [p.index for p in select_rewrite_candidates([summary, *filler], "Build things.")]
    assert offered == [0, *range(1, MAX_REWRITE_CANDIDATES)]
