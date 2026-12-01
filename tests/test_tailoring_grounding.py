"""Resume rewrites may use a posting's wording only for skills the resume already shows.

The motivating case: on a real CV and the Blue Light Card posting, the stronger local model rewrote a
summary to include "n8n" and "Claude Code" although the CV has neither (the match step itself listed n8n
as missing). Only the prompt forbade it; these tests pin the code-level guard."""

from jobs.docx_tailor import Rewrite, SourceParagraph, TargetedEdits, TARGETED_PROMPT_VERSION, generate_targeted_edits
from jobs.grounding import posting_terms, unsupported_claims
from llm_provider import StructuredResult

ORIGINAL = "Built RAG pipelines and tool-calling agents with FastAPI services for document search."
SUPPORT = ORIGINAL + " Python, LLM APIs, MCP servers, guardrails and evals for model outputs."


# --- the vocabulary check -------------------------------------------------------------------


def test_a_tool_the_resume_never_mentions_is_flagged():
    assert unsupported_claims("Automated workflows in n8n and Claude Code.", ORIGINAL, SUPPORT) == ["n8n", "Claude Code"]


def test_a_term_the_paragraph_already_states_is_not_a_new_claim():
    original = "Built webhooks for order events."
    assert unsupported_claims("Built reliable webhooks for order events.", original, original) == []


def test_a_term_shown_elsewhere_in_the_resume_is_supported_and_case_does_not_matter():
    assert unsupported_claims("Shipped features with FASTAPI and Python.", "Shipped features.", SUPPORT + " fastapi") == []


def test_concepts_accept_honest_evidence_but_tools_need_their_name():
    # "agents" is evidence for "AI agents"; nothing short of the name is evidence for n8n or LangGraph
    assert unsupported_claims("Built AI agents for document search.", "Built search.", SUPPORT) == []
    assert sorted(unsupported_claims("Built multi-agent systems on LangGraph.", "Built search.", SUPPORT)) == ["LangGraph", "multi-agent systems"]


def test_java_does_not_license_javascript_and_javascript_is_not_java():
    assert unsupported_claims("Wrote JavaScript services.", "Wrote services.", "Experienced in Java and Spring.") == ["JavaScript"]
    assert unsupported_claims("Wrote Java services.", "Wrote services.", "Experienced in JavaScript.") == ["Java"]


def test_posting_terms_split_what_the_resume_shows_from_what_it_does_not_most_mentioned_first():
    posting = "We use n8n, n8n and more n8n, plus RAG, MCP and TypeScript. Webhooks and RAG pipelines too."
    supported, unsupported = posting_terms(posting, SUPPORT)
    assert supported[:2] == ["RAG", "MCP"]  # RAG is mentioned twice
    assert unsupported == ["n8n", "webhooks", "TypeScript"]  # equal mentions keep the vocabulary's order


# --- how the tailoring step uses it ---------------------------------------------------------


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
    honest = "Built RAG pipelines and AI agents (FastAPI, MCP) for document search; wrote service glue code."
    p = _Provider(_edits((4, honest)))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {4: honest} and warnings == []


def test_the_prompt_tells_the_model_which_keywords_are_supported_and_which_to_avoid_and_gives_a_budget():
    p = _Provider(_edits())
    generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    prompt = p.prompts[0]
    shows = prompt.split("ALREADY SHOWS")[1].split("\n")[0]
    avoids = prompt.split("DOES NOT SHOW")[1].split("\n")[0]
    assert "RAG" in shows and "MCP" in shows and "AI agents" in shows
    assert "n8n" in avoids and "webhooks" in avoids and "RAG" not in avoids
    assert f"limit {len(CAND[0].text)} chars; aim for {int(len(CAND[0].text) * 0.9)}" in prompt


def test_the_gap_list_comes_from_the_text_not_from_the_models_guess():
    p = _Provider(_edits(missing=["LLM API integration", "Hybrid search implementation"]))
    _, gaps, _ = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert gaps == ["n8n", "webhooks"]  # what the posting names and the resume does not show


def test_the_models_gap_list_is_only_a_fallback_when_nothing_checkable_is_named():
    p = _Provider(_edits(missing=["Go"]))
    _, gaps, _ = generate_targeted_edits(CAND, "JOB\n\nBuild things.\n\n", provider=p, support_text=SUPPORT)
    assert gaps == ["Go"]


def test_without_a_support_text_only_the_offered_paragraphs_count_as_evidence():
    p = _Provider(_edits((4, "Built RAG pipelines and agents with Docker for document search; wrote glue code.")))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p)
    assert edits == {} and "Docker" in warnings[0]


def test_a_shortened_retry_that_adds_a_claim_is_not_applied_either():
    too_long = ORIGINAL + " Also wrote the integration glue between services for a team. Extra words appended here."
    p = _Provider(_edits((4, too_long)), _edits((4, "Built RAG pipelines and agents with n8n for document search.")))
    edits, _, warnings = generate_targeted_edits(CAND, POSTING, provider=p, support_text=SUPPORT)
    assert edits == {}
    assert any("n8n" in w for w in warnings)


def test_the_prompt_version_changed_so_old_cached_documents_are_not_reused():
    assert TARGETED_PROMPT_VERSION == "docx-edits-v4"


# --- which bullets are offered ----------------------------------------------------------------

from jobs.docx_tailor import MAX_REWRITE_CANDIDATES, select_rewrite_candidates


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
