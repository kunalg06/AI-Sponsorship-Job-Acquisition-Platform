"""Resume rewrites may use a posting's wording only for skills the resume already shows.

The tailoring step asks a small local model to reword a few bullets with the job's own keywords. A
model will happily add a tool the candidate never used (an experiment on a real CV and posting got
"n8n" and "Claude Code" written into a summary that had neither). The project's rule is that
tailoring never invents skills, and until now only the prompt enforced it.

This module enforces it in code, deterministically and auditably: a fixed vocabulary of named tools,
languages, platforms and AI-engineering concepts. For each term it records how the term would appear
in text (`appears`) and what counts as evidence in the resume (`evidence`, deliberately looser for
concepts: "agents" is evidence for "AI agents", but nothing short of the name is evidence for n8n).

Two readings of "shown by the resume", on purpose:
- a rewrite is allowed to use a term when the LOOSE evidence is there (honest rewording of work the
  resume does describe);
- the gap list never lets loose evidence hide a gap: a term the resume shows only loosely is still
  reported to the candidate as not confirmed by name.

Words that are also ordinary English (React, Rust, Spring, Swift, Spark, Go, Cursor, Sentry, Gemini,
Copilot, Chroma, "RAG status" ...) match only in their skill spelling:
- capitalised as the tool is written (Go only in a skill position, see below);
- React, Rust, Spring, Swift and Spark also in any case when the word sits in a skill list
  ("Java, Spring, Hibernate") or after "with", "using", "in", "and" or "or" at the end of a phrase;
- Cursor, Sentry, Copilot, Gemini and Chroma also in any case in a skill list or after "with"/"using";
- Go is read capitalised in those positions ("Languages: Go, Python", "with Go", "Python and Go"), and
  lowercase only inside a strict list ("python, go, sql").
Known false positives, the price of never missing the skill spelling: a capitalised ordinary word that
starts a sentence or heading ("Swift delivery of ...", "Spark growth ..."), a season after a cue word
("starts in spring."), and a skill word inside a hyphenated phrase ("Cursor-based pagination").
Text is compared with line endings, bullets, dashes and "&" between words read as list separators and
hyphens read as spaces, so "vector-search" and "vector search" are the same thing.

Limits, stated plainly: this only knows the vocabulary below, so it cannot catch every invented claim
(it does not check invented numbers or seniority words at all). It is a guard on the common,
checkable ones, not a proof that a rewrite is truthful; the prompt and the human review of the result
still matter. `GROUNDING_VERSION` is a hash of this file's source (line endings ignored) and is part of
the document cache key, so a cached document is never reused after the guard (vocabulary or logic) changed.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple, Optional


@dataclass(frozen=True)
class SkillTerm:
    name: str
    appears: re.Pattern
    evidence: re.Pattern


def _t(name: str, appears: str, evidence: Optional[str] = None) -> SkillTerm:
    """Patterns are case-insensitive; `(?-i:...)` inside a pattern makes that part case-sensitive,
    used for words that are also ordinary English."""
    return SkillTerm(name, re.compile(appears, re.I), re.compile(evidence or appears, re.I))


# Where an ordinary-English word can be taken as a skill in any case: in a list, or after a cue word,
# and at the end of its phrase ("skills: react, node", "experience with react", "Python and Go.").
# Cue words match in any case ("With Go"), whatever case the skill word itself must have.
_LIST_BEFORE = r"(?m:^)|(?<=[,;|/(:] )|(?<=[,;|/(:])"
_WITH_BEFORE = r"(?<=\b(?i:with) )|(?<=\b(?i:using) )"
_CUE_BEFORE = r"(?<=\b(?i:in) )|(?<=\b(?i:and) )|(?<=\b(?i:or) )"
_AFTER = r"(?=[ \t]*(?:[,;|/).]|(?m:$)|\b(?:and|or)\b))"


def _in_a_skill_position(word: str) -> str:
    """In a list, or after with/using/in/and/or, at the end of the phrase."""
    return rf"(?:{_LIST_BEFORE}|{_WITH_BEFORE}|{_CUE_BEFORE}){word}\b{_AFTER}"


def _listed(word: str) -> str:
    """Narrower, for words like cursor that are common in ordinary prose: in a list or after with/using."""
    return rf"(?:{_LIST_BEFORE}|{_WITH_BEFORE}){word}\b{_AFTER}"


# lowercase "go" only inside a strict list: "python, go, sql" (never "come and go.")
_STRICT_LIST_GO = r"(?<=[,;|/(:] )go(?=[ \t]*(?:[,;|/).]|(?m:$)))"


# Named tools, languages and platforms: only the name itself is evidence.
# Concepts: a looser evidence pattern, so honest rewording of work the resume does show is allowed.
SKILL_TERMS: tuple[SkillTerm, ...] = (
    # automation and integration platforms
    _t("n8n", r"\bn8n\b"),
    _t("Zapier", r"\bzapier\b"),
    _t("Make (Integromat)", r"\bmake\.com\b|\bintegromat\b"),
    _t("webhooks", r"\bwebhooks?\b"),
    _t("OAuth", r"\boauth\s?2?\b"),
    _t("REST APIs", r"\brest(ful)?\s+apis?\b", r"\brest(ful)?\b|\bapis?\b|fastapi|flask|django"),
    _t("GraphQL", r"\bgraphql\b"),
    _t("Kafka", r"\bkafka\b"),
    _t("RabbitMQ", r"\brabbitmq\b"),
    _t("Salesforce", r"\bsalesforce\b"),
    _t("HubSpot", r"\bhubspot\b"),
    # languages
    _t("Python", r"\bpython\d?\b"),
    # PostgreSQL, MySQL and SQLite are loose evidence for "SQL": a rewrite may say it, the gap list still asks
    _t("SQL", r"\bsql\b", r"\bsql\b|postgres|mysql|sqlite|mssql"),
    _t("JavaScript", r"\bjavascript\b"),
    _t("TypeScript", r"\btypescript\b"),
    _t("Node.js", r"\bnode\.?\s?js\b"),
    _t("Java", r"\bjava\b"),
    # "Go" is also a verb, so it counts as a skill only as "Golang" or, capitalised, in a skill position
    _t("Go", rf"\bgolang\b|(?-i:{_in_a_skill_position('Go')})|(?-i:{_STRICT_LIST_GO})"),
    _t("Rust", rf"(?-i:\bRust\b)|{_in_a_skill_position('rust')}"),
    _t("C#", r"\bc#"),
    _t("C++", r"\bc\+\+"),
    _t("Ruby", r"\bruby\b"),
    _t("PHP", r"\bphp\b"),
    _t("Scala", r"\bscala\b"),
    _t("Kotlin", r"\bkotlin\b"),
    _t("Swift", rf"(?-i:\bSwift\b)|{_in_a_skill_position('swift')}"),
    # frameworks
    _t("React", rf"(?-i:\bReact\b)|\breact\.?\s?js\b|{_in_a_skill_position('react')}"),
    _t("Next.js", r"\bnext\.?\s?js\b"),
    _t("Angular", r"\bangular\b"),
    _t("Vue", r"\bvue(\.?\s?js)?\b"),
    _t("Spring", rf"\bspring\s?boot\b|(?-i:\bSpring\s+(?:MVC|Framework|Security|Cloud|Data|Batch)\b)|{_in_a_skill_position('spring')}"),
    _t("Django", r"\bdjango\b"),
    _t("Flask", r"\bflask\b"),
    # data and ML
    _t("PostgreSQL", r"\bpostgres(?:ql)?\b"),
    _t("MySQL", r"\bmysql\b"),
    _t("MongoDB", r"\bmongo(?:db)?\b"),
    _t("Redis", r"\bredis\b"),
    _t("Spark", rf"(?-i:\bSpark\b)|\bpyspark\b|\bapache\s+spark\b|{_in_a_skill_position('spark')}"),
    _t("Airflow", r"\bairflow\b"),
    _t("dbt", r"\bdbt\b"),
    _t("Snowflake", r"\bsnowflake\b(?!\s+schema)"),
    _t("pandas", r"\bpandas\b"),
    _t("NumPy", r"\bnumpy\b"),
    _t("scikit-learn", r"\bscikit.?learn\b|\bsklearn\b"),
    _t("PyTorch", r"\bpytorch\b"),
    _t("TensorFlow", r"\btensorflow\b"),
    # cloud and delivery
    _t("AWS", r"\baws\b|amazon web services"),
    _t("AWS Lambda", r"\baws\s+lambda\b"),
    _t("Azure", r"\bazure\b"),
    _t("GCP", r"\bgcp\b|google cloud"),
    _t("Kubernetes", r"\bkubernetes\b|\bk8s\b"),
    _t("Docker", r"\bdocker\b"),
    _t("Terraform", r"\bterraform\b"),
    _t("Jenkins", r"\bjenkins\b"),
    _t("GitHub Actions", r"\bgithub\s+actions\b"),
    _t("CI/CD", r"\bci\s?/?\s?cd\b"),
    _t("Linux", r"\blinux\b"),
    # observability and evaluation tooling
    _t("Grafana", r"\bgrafana\b"),
    _t("Prometheus", r"\bprometheus\b"),
    _t("Datadog", r"\bdatadog\b"),
    _t("Langfuse", r"\blangfuse\b"),
    _t("LangSmith", r"\blangsmith\b"),
    _t("MLflow", r"\bmlflow\b"),
    _t("Weights & Biases", r"\bwandb\b|weights\s?(?:&|and|,)\s?biases"),
    _t("Sentry", rf"(?-i:\bSentry\b)|{_listed('sentry')}"),
    _t("OpenTelemetry", r"\bopentelemetry\b"),
    # AI tools, providers and frameworks
    _t("Claude Code", r"\bclaude\s+code\b"),
    _t("Cursor", rf"(?-i:\bCursor\b)|{_listed('cursor')}"),
    _t("Copilot", rf"(?-i:\bCopilot\b)|{_listed('copilot')}"),
    _t("OpenAI", r"\bopenai\b|(?-i:\bOpen AI\b)"),
    _t("Anthropic", r"\banthropic\b"),
    _t("Gemini", rf"(?-i:\bGemini\b)|{_listed('gemini')}"),
    _t("LangChain", r"\blang\s?chain\b"),
    _t("LangGraph", r"\blang\s?graph\b"),
    _t("LlamaIndex", r"\bllama\s?index\b"),
    _t("CrewAI", r"\bcrewai\b"),
    _t("AutoGen", r"\bautogen\b"),
    _t("Hugging Face", r"\bhugging\s?face\b"),
    _t("Pinecone", r"\bpinecone\b"),
    _t("Chroma", rf"(?-i:\bChroma(?:DB)?\b)|\bchromadb\b|{_listed('chroma')}"),
    _t("FAISS", r"\bfaiss\b"),
    _t("Weaviate", r"\bweaviate\b"),
    _t("Qdrant", r"\bqdrant\b"),
    _t("Milvus", r"\bmilvus\b"),
    _t("pgvector", r"\bpgvector\b"),
    _t("Elasticsearch", r"\belasticsearch\b"),
    # concepts: looser evidence
    _t("AI agents", r"\bai\s+agents?\b|\bagentic\b", r"\bagents?\b|\bagentic\b"),
    _t("multi-agent systems", r"\bmulti.?agent\b", r"\bmulti.?agent\b|orchestrat|langgraph|crewai|autogen"),
    _t("human-in-the-loop", r"\bhuman.in.the.loop\b|\bhitl\b"),
    _t("MCP", r"\bmcp\b|model context protocol"),
    _t(
        "RAG",
        r"(?-i:\bRAG\b(?!\)?\s*:?\s*(?:status|rating|report)\b))|\bretrieval.augmented\b",
        r"(?-i:\bRAG\b(?!\)?\s*:?\s*(?:status|rating|report)\b))|retrieval|vector|embedding",
    ),
    _t("embeddings", r"\bembeddings?\b", r"\bembeddings?\b|\brag\b|vector"),
    _t("vector search", r"\bvector\s+(database|db|search|store|index)", r"vector|faiss|chroma|pinecone|qdrant|weaviate|milvus|pgvector|\brag\b|embedding"),
    _t("hybrid search", r"\bhybrid\s+search\b"),
    _t("knowledge graphs", r"\bknowledge\s+graphs?\b"),
    _t("guardrails", r"\bguardrails?\b", r"guardrail|safety|moderation|hallucinat|red.?team|prompt injection"),
    _t("evals", r"\bevals?\b|\bevaluation\s+(harness|framework|suite)", r"\bevals?\b|evaluat|benchmark"),
    _t("prompt injection", r"\bprompt\s+injection\b"),
    _t("prompt engineering", r"\bprompt\s+engineering\b", r"\bprompt"),
    _t("context engineering", r"\bcontext\s+engineering\b"),
    _t("LLM APIs", r"\bllm\s+apis?\b", r"\bllms?\b|openai|anthropic|claude|gemini|\bgpt\b"),
)

def vocabulary_version(terms: tuple[SkillTerm, ...]) -> str:
    return hashlib.sha256(
        "\n".join(f"{t.name}\t{t.appears.pattern}\t{t.evidence.pattern}" for t in terms).encode("utf-8")
    ).hexdigest()[:10]


def source_version(source: bytes) -> str:
    """Line endings are ignored: the same source checked out with CRLF or LF is the same guard."""
    return hashlib.sha256(source.replace(b"\r\n", b"\n")).hexdigest()[:10]


def _grounding_version() -> str:
    try:
        return source_version(Path(__file__).read_bytes())
    except OSError:  # no source file to read (zipped install): the vocabulary alone is the best available
        return vocabulary_version(SKILL_TERMS)


# Part of the document cache key: it follows this file's source, so a change to the vocabulary OR to how
# it is applied (normalisation, the gap split, the merge) makes documents made under the old guard be
# regenerated instead of reused.
GROUNDING_VERSION = _grounding_version()


_HYPHEN = re.compile(r"(?<=\w)[-\u2010\u2011\u2012\u2013](?=\w)")
_LINE_END = re.compile(r"\r\n?")
_BULLET_LEAD = re.compile(r"(?m)^[ \t]*[\u2022\u00b7\u25cf\u25aa\u2023\u25e6*\u2013\u2014-][ \t]+")
_SEPARATOR = re.compile(r"[ \t]+[\u2022\u00b7\u25cf\u25aa\u2023\u25e6\u2013\u2014&-][ \t]+")
_SPACES = re.compile(r"[ \t]+")


def _norm(text: str) -> str:
    """The text as the patterns read it: one kind of line end, a leading bullet dropped, bullets, dashes and
    "&" between words read as list commas, runs of spaces and tabs as one space, and hyphens inside a word
    as spaces (so "vector-search" and "vector search" compare equal)."""
    text = _LINE_END.sub("\n", text)
    text = _BULLET_LEAD.sub("", text)
    text = _SEPARATOR.sub(", ", text)
    text = _SPACES.sub(" ", text)
    return _HYPHEN.sub(" ", text)


def _present(term: SkillTerm, text: str) -> bool:
    return bool(term.appears.search(_norm(text)))


def _loosely_supported(term: SkillTerm, support_text: str) -> bool:
    return bool(term.evidence.search(_norm(support_text)))


def _named_in(term: SkillTerm, support_text: str) -> bool:
    """The resume names the skill itself (the strict reading, used for the gap list)."""
    return bool(term.appears.search(_norm(support_text)))


def unsupported_claims(new_text: str, original_text: str, support_text: str) -> list[str]:
    """Terms a rewrite introduces that its paragraph did not already state and the resume does not
    support (loosely, for concepts). Empty means nothing checkable was invented."""
    claims = []
    for term in SKILL_TERMS:
        if _present(term, new_text) and not _present(term, original_text) and not _loosely_supported(term, support_text):
            claims.append(term.name)
    return claims


def relevance(paragraph_text: str, posting_text: str) -> int:
    """How many vocabulary terms the posting names that this paragraph already shows (by the looser
    evidence pattern). Used to offer the model the bullets that have something to reword toward."""
    return sum(
        1 for term in SKILL_TERMS if _present(term, posting_text) and term.evidence.search(_norm(paragraph_text))
    )


class PostingTerms(NamedTuple):
    shown: list[str]  # the resume names these itself: safe to use the posting's wording
    loose: list[str]  # shown only loosely ("agents" for "AI agents"): allowed in a rewrite, still a gap
    absent: list[str]  # not shown at all: never to be written
    gaps: list[str]  # loose + absent, most-mentioned first: what the candidate is told is not confirmed


def posting_terms(posting_text: str, support_text: str, *, limit: int = 12) -> PostingTerms:
    """The vocabulary terms the posting mentions, split by how well the resume shows them, most-mentioned
    first (equal counts in name order, so the result does not depend on how the vocabulary is ordered)."""
    posting = _norm(posting_text)
    scored = []
    for term in SKILL_TERMS:
        hits = len(term.appears.findall(posting))
        if hits:
            scored.append((hits, term))
    scored.sort(key=lambda pair: (-pair[0], pair[1].name.casefold()))
    shown, loose, absent = [], [], []
    for _, term in scored:
        if _named_in(term, support_text):
            shown.append(term.name)
        elif _loosely_supported(term, support_text):
            loose.append(term.name)
        else:
            absent.append(term.name)
    gaps = [t.name for _, t in scored if t.name in loose or t.name in absent]
    return PostingTerms(shown[:limit], loose[:limit], absent[:limit], gaps[:limit])


def _names_a_vocabulary_skill(text: str) -> bool:
    """By the term's patterns, or by its own name in any case ("react", "rust experience")."""
    for term in SKILL_TERMS:
        if _present(term, text):
            return True
        if len(term.name) >= 3 and re.search(rf"(?<![A-Za-z]){re.escape(term.name)}(?![A-Za-z])", text, re.I):
            return True
    return False


def merge_gaps(text_gaps: list[str], model_gaps: list[str], *, limit: int = 5) -> list[str]:
    """The gaps found in the text first, then any the model reported that name nothing in the vocabulary
    (a skill the vocabulary knows is decided by the text check, never by the model's guess, which once
    called a skill the resume has a gap)."""
    out = list(text_gaps)
    seen = {g.casefold() for g in out}
    for gap in model_gaps:
        if _names_a_vocabulary_skill(gap) or gap.casefold() in seen:
            continue
        out.append(gap)
        seen.add(gap.casefold())
    return out[:limit]
