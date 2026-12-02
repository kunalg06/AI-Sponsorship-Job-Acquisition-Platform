"""Resume rewrites may use a posting's wording only for skills the resume already shows.

The motivating case: on a real CV and posting, the stronger local model rewrote a summary to include
"n8n" and "Claude Code" although the CV has neither (the match step itself listed n8n as missing). Only
the prompt forbade it; these tests pin the code-level vocabulary guard in `jobs.grounding`."""

from pathlib import Path

import jobs.grounding as grounding
from jobs.grounding import (
    GROUNDING_VERSION,
    SKILL_TERMS,
    merge_gaps,
    posting_terms,
    relevance,
    source_version,
    unsupported_claims,
    vocabulary_version,
)

ORIGINAL = "Built RAG pipelines and tool-calling agents with FastAPI services for document search."
SUPPORT = ORIGINAL + " Python, LLM APIs, MCP servers, guardrails and evals for model outputs."


# --- what counts as a new claim ---------------------------------------------------------------


def test_a_tool_the_resume_never_mentions_is_flagged():
    assert unsupported_claims("Automated workflows in n8n and Claude Code.", ORIGINAL, SUPPORT) == ["n8n", "Claude Code"]


def test_a_term_the_paragraph_already_states_is_not_a_new_claim():
    original = "Built webhooks for order events."
    assert unsupported_claims("Built reliable webhooks for order events.", original, original) == []


def test_a_term_shown_elsewhere_in_the_resume_is_supported_and_case_does_not_matter():
    claim = "Shipped features with N8N and Docker."
    assert unsupported_claims(claim, "Shipped features.", "Shipped features.") == ["n8n", "Docker"]  # no support: flagged
    assert unsupported_claims(claim, "Shipped features.", "Shipped features. Used n8n, docker.") == []


def test_concepts_accept_honest_evidence_but_tools_need_their_name():
    # "agents" is evidence for "AI agents"; nothing short of the name is evidence for n8n or LangGraph
    assert unsupported_claims("Built AI agents for document search.", "Built search.", SUPPORT) == []
    assert sorted(unsupported_claims("Built multi-agent systems on LangGraph.", "Built search.", SUPPORT)) == ["LangGraph", "multi-agent systems"]


def test_java_does_not_license_javascript_and_javascript_is_not_java():
    assert unsupported_claims("Wrote JavaScript services.", "Wrote services.", "Experienced in Java and Spring Boot.") == ["JavaScript"]
    assert unsupported_claims("Wrote Java services.", "Wrote services.", "Experienced in JavaScript.") == ["Java"]


def test_common_stack_terms_are_checked_too():
    claim = "Built Python and SQL pipelines on Postgres with CI/CD, in C++ and Linux."
    assert sorted(unsupported_claims(claim, "Built pipelines.", "Built pipelines.")) == ["C++", "CI/CD", "Linux", "PostgreSQL", "Python", "SQL"]
    assert unsupported_claims("Built Python pipelines.", "Built pipelines.", "Wrote Python.") == []


# --- everyday words are not skills ---------------------------------------------------------------


def test_everyday_words_are_not_read_as_skills():
    prose = "We react quickly to incidents; a spring internship; a database cursor; sentry duty; RAG status report; rust-proof."
    assert unsupported_claims(prose, "x", "x") == []
    shown, loose, absent, gaps = posting_terms(prose + " We go to market and Go getters.", "x")
    assert shown == loose == absent == gaps == []


def test_the_skill_spellings_of_those_words_are_read():
    claim = "Built React apps on Spring Boot, tracked errors in Sentry, wrote Rust, and used Cursor with a RAG pipeline."
    assert sorted(unsupported_claims(claim, "x", "x")) == ["Cursor", "RAG", "React", "Rust", "Sentry", "Spring"]


def test_go_is_a_skill_only_as_golang_or_in_a_skill_position():
    assert unsupported_claims("Wrote Golang services.", "x", "x") == ["Go"]
    assert sorted(unsupported_claims("Wrote services in Python, Go, SQL.", "x", "x")) == ["Go", "Python", "SQL"]
    assert unsupported_claims("Built services in Go.", "x", "x") == ["Go"]
    assert unsupported_claims("Go further for customers; we go to market; Go-to-market plans.", "x", "x") == []


def test_a_resume_that_lists_go_in_any_common_layout_supports_golang():
    for resume in ("Languages: Go, Python", "Python and Go", "Python,Go,SQL", "Go, Python", "Skills | Go | SQL", "Backend (Go)"):
        assert unsupported_claims("Wrote Golang services.", "x", resume) == [], resume


def test_each_skill_word_in_a_list_or_after_a_cue_is_read_in_any_case():
    claim = "Built React and Spring and Rust and Swift and Spark things."
    supported_by = {
        "skills: react, node": {"React"},
        "Java, spring, Hibernate": {"Spring"},
        "REACT, RUST": {"React", "Rust"},
        "built with swift.": {"Swift"},
        "Python and SPARK": {"Spark"},
    }
    every_word = {"React", "Spring", "Rust", "Swift", "Spark"}
    for resume, words in supported_by.items():
        assert set(unsupported_claims(claim, "x", resume)) == every_word - words, resume
    assert unsupported_claims("Built Spring Boot services.", "x", "Java, Spring, Hibernate") == []
    # a posting that says it in lowercase is still read
    assert posting_terms("experience with react", "x").gaps == ["React"]
    assert posting_terms("Languages: rust, swift", "x").gaps == ["Rust", "Swift"]


def test_the_cue_words_match_in_any_case_so_a_capitalised_cue_does_not_hide_go():
    for text in ("With Go and Python.", "Using Go.", "In Go.", "Python AND Go"):
        assert "Go" in posting_terms(text, "x").gaps, text


def test_lowercase_go_is_read_only_inside_a_strict_list():
    assert posting_terms("Languages: python, go", "x").gaps == ["Go", "Python"]  # equal counts in name order
    assert "Go" not in posting_terms("They come and go. Let's go to market. Go-to-market.", "x").gaps


def test_bullets_dashes_ampersands_tabs_and_crlf_still_make_a_skill_list():
    for text in ("• Go\n", "- Go\n", "Go & Rust", "Go \u2013 Python", "Python \u2022 Go \u2022 SQL", "Languages:\tGo", "Python,  Go",
                 "Go \u00b7 Python", "Languages: Python, Go\r\n", "Experience: Go\r\nPython"):
        assert "Go" in posting_terms(text, "x").gaps, repr(text)
    assert posting_terms("We use Weights & Biases.", "x").gaps == ["Weights & Biases"]  # "&" is still part of a name


def test_lowercase_tool_names_in_a_cv_list_are_evidence():
    assert unsupported_claims("Used Copilot, Gemini, Chroma, Sentry and Cursor.", "x", "tools: copilot, gemini, chroma, sentry, cursor") == []
    assert unsupported_claims("Used Cursor.", "x", "Opened a database cursor; the cursor moved.") == ["Cursor"]  # prose is not evidence


def test_variants_of_a_skill_name_are_evidence():
    assert unsupported_claims("Wrote Python.", "x", "Python3, pandas") == []
    # PostgreSQL / MySQL are loose evidence for SQL: a rewrite may say it, the gap list still asks for the name
    assert unsupported_claims("Wrote SQL queries.", "x", "PostgreSQL, MySQL") == []
    assert posting_terms("SQL experience", "PostgreSQL").gaps == ["SQL"]


def test_rag_status_is_not_rag_but_a_rag_reporting_assistant_is():
    assert posting_terms("Red Amber Green (RAG) status; RAG: rating; RAG report due.", "x").gaps == []
    assert unsupported_claims("Built a RAG reporting assistant.", "x", "x") == ["RAG"]


def test_the_words_stay_ordinary_outside_a_skill_position():
    prose = "Spring 2024 internship; we hire in spring 2025; react quickly; a rust-proof door; swift delivery; spark interest."
    assert unsupported_claims(prose, "x", "x") == []


# --- spelling variants ---------------------------------------------------------------------------


def test_hyphen_and_space_spellings_are_the_same_thing():
    assert unsupported_claims("Built vector-search over documents.", "Built vector search over documents.", "x") == []
    assert unsupported_claims("Built hybrid-search ranking.", "x", "Did hybrid search.") == []


def test_variant_spellings_of_a_tool_are_read_and_count_as_evidence():
    assert unsupported_claims("Built ReactJS and Node JS apps with Open AI and Lang Chain.", "x", "x") == [
        "Node.js", "React", "OpenAI", "LangChain",
    ]
    assert unsupported_claims("Built React apps.", "x", "Wrote ReactJS and react.js front ends.") == []


# --- what the posting names and the gap list -------------------------------------------------------


def test_posting_terms_split_what_the_resume_shows_from_what_it_does_not_most_mentioned_first():
    posting = "We use n8n, n8n and more n8n, plus RAG, MCP and TypeScript. Webhooks and RAG pipelines too."
    terms = posting_terms(posting, SUPPORT)
    assert terms.shown[:2] == ["RAG", "MCP"]  # RAG is mentioned twice
    assert terms.absent == ["n8n", "TypeScript", "webhooks"]  # equal mentions are in name order
    assert terms.gaps == terms.absent


def test_a_term_shown_only_loosely_is_allowed_in_a_rewrite_but_still_a_gap():
    # "agents" in the resume is loose evidence for "AI agents": a rewrite may use the words, the gap list says it is not named
    terms = posting_terms("We need AI agents and RAG.", "Built tool-calling agents and RAG pipelines.")
    assert terms.shown == ["RAG"] and terms.loose == ["AI agents"] and terms.absent == []
    assert terms.gaps == ["AI agents"]
    assert unsupported_claims("Built AI agents.", "Built search.", "Built tool-calling agents.") == []


def test_loose_evidence_does_not_hide_a_gap_when_the_resume_says_something_else_entirely():
    # "evaluated vendors" is loose evidence for evals, "estate agents" for AI agents: both stay gaps
    terms = posting_terms("Experience with evals and AI agents.", "Evaluated vendors for an estate agents chain.")
    assert terms.shown == [] and sorted(terms.gaps) == ["AI agents", "evals"]


def test_merge_gaps_keeps_text_gaps_first_and_only_adds_skills_the_vocabulary_does_not_know():
    merged = merge_gaps(["n8n"], ["Snowflake migration", "n8n", "Leadership", "Hybrid search implementation", "LLM API integration"])
    # Snowflake is in the vocabulary now, so the text check decides it; hybrid search / LLM APIs likewise
    assert merged == ["n8n", "Leadership"]
    # a skill the vocabulary knows is the text check's to decide whatever the case of the model's words
    assert merge_gaps([], ["react", "rust experience", "Go-to-market skills"]) == ["Go-to-market skills"]
    assert merge_gaps([], ["Python3 data work", "Leadership"]) == ["Leadership"]  # a digit on the name does not hide it
    assert merge_gaps([], ["Domain expertise", "domain expertise"]) == ["Domain expertise"]
    assert merge_gaps([], [f"gap {i}" for i in range(9)], limit=5) == [f"gap {i}" for i in range(5)]


def test_an_employer_that_shares_a_skills_name_is_a_visible_gap_never_a_hidden_one():
    # decision: the employer's name is not stripped from the posting. "Cursor is hiring" lists Cursor
    # (a gap the candidate can ignore), and a real "Snowflake experience" at Snowflake is never hidden.
    assert posting_terms("Cursor is hiring. We build Python tools.", "x").gaps == ["Cursor", "Python"]
    assert posting_terms("Snowflake needs Snowflake experience.", "x").gaps == ["Snowflake"]
    assert posting_terms("We need React.", "x").gaps == ["React"]


def test_domain_phrases_that_are_not_skills_are_not_read_as_skills():
    assert posting_terms("Red Amber Green (RAG) status; RAG: status; star and snowflake schema; an open AI ecosystem.", "x").gaps == []
    assert sorted(unsupported_claims("Open AI, CICD, CI-CD, CI/CD, Snowflake.", "x", "x")) == ["CI/CD", "OpenAI", "Snowflake"]


def test_relevance_counts_the_posting_terms_a_paragraph_shows():
    assert relevance("Built RAG pipelines and tool-calling agents.", "We need RAG and AI agents.") == 2
    assert relevance("Handled routine office tasks.", "We need RAG and AI agents.") == 0


def test_the_guard_version_follows_the_source_so_a_logic_change_busts_the_cache_too():
    assert GROUNDING_VERSION == source_version(Path(grounding.__file__).read_bytes())
    assert source_version(b"a\r\nb") == source_version(b"a\nb")  # a checkout's line endings are not a change
    assert source_version(b"def _norm(): ...") != source_version(b"def _norm(): ... # changed")
    assert vocabulary_version(SKILL_TERMS[:-1]) != vocabulary_version(SKILL_TERMS)  # the fallback follows the vocabulary
