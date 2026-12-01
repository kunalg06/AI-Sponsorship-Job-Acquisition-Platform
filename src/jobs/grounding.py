"""Resume rewrites may use a posting's wording only for skills the resume already shows.

The tailoring step asks a small local model to reword a few bullets with the job's own keywords. A
model will happily add a tool the candidate never used (an experiment on a real CV and posting got
"n8n" and "Claude Code" written into a summary that had neither). The project's rule is that
tailoring never invents skills, and until now only the prompt enforced it.

This module enforces it in code, deterministically and auditably: a fixed vocabulary of named tools,
languages, platforms and AI-engineering concepts. For each term it records how the term would appear
in text (`appears`) and what counts as evidence in the resume (`evidence`, deliberately looser for
concepts: "agents" is evidence for "AI agents", but nothing short of the name is evidence for n8n).

Limits, stated plainly: this only knows the vocabulary below, so it cannot catch every invented claim.
It is a guard on the common, checkable ones, not a proof that a rewrite is truthful; the prompt and
the human review of the result still matter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class SkillTerm:
    name: str
    appears: re.Pattern
    evidence: re.Pattern


def _t(name: str, appears: str, evidence: Optional[str] = None) -> SkillTerm:
    return SkillTerm(name, re.compile(appears, re.I), re.compile(evidence or appears, re.I))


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
    _t("JavaScript", r"\bjavascript\b"),
    _t("TypeScript", r"\btypescript\b"),
    _t("Node.js", r"\bnode\.?js\b"),
    _t("Java", r"\bjava\b"),
    _t("Go", r"\bgolang\b"),
    _t("Rust", r"\brust\b"),
    _t("C#", r"\bc#"),
    _t("Ruby", r"\bruby\b"),
    _t("PHP", r"\bphp\b"),
    _t("Scala", r"\bscala\b"),
    _t("Kotlin", r"\bkotlin\b"),
    # frameworks
    _t("React", r"\breact(\.js)?\b"),
    _t("Next.js", r"\bnext\.?js\b"),
    _t("Angular", r"\bangular\b"),
    _t("Vue", r"\bvue(\.js)?\b"),
    _t("Spring", r"\bspring\s?boot\b|\bspring\b"),
    _t("Django", r"\bdjango\b"),
    _t("Flask", r"\bflask\b"),
    # cloud and delivery
    _t("AWS", r"\baws\b|amazon web services"),
    _t("Azure", r"\bazure\b"),
    _t("GCP", r"\bgcp\b|google cloud"),
    _t("Kubernetes", r"\bkubernetes\b|\bk8s\b"),
    _t("Docker", r"\bdocker\b"),
    _t("Terraform", r"\bterraform\b"),
    # observability and evaluation tooling
    _t("Grafana", r"\bgrafana\b"),
    _t("Prometheus", r"\bprometheus\b"),
    _t("Datadog", r"\bdatadog\b"),
    _t("Langfuse", r"\blangfuse\b"),
    _t("LangSmith", r"\blangsmith\b"),
    _t("MLflow", r"\bmlflow\b"),
    _t("Weights & Biases", r"\bwandb\b|weights\s?(&|and)\s?biases"),
    _t("Sentry", r"\bsentry\b"),
    _t("OpenTelemetry", r"\bopentelemetry\b"),
    # AI tools, providers and frameworks
    _t("Claude Code", r"\bclaude\s+code\b"),
    _t("Cursor", r"\bcursor\b"),
    _t("Copilot", r"\bcopilot\b"),
    _t("OpenAI", r"\bopenai\b"),
    _t("Anthropic", r"\banthropic\b"),
    _t("Gemini", r"\bgemini\b"),
    _t("LangChain", r"\blangchain\b"),
    _t("LangGraph", r"\blanggraph\b"),
    _t("LlamaIndex", r"\bllama\s?index\b"),
    _t("CrewAI", r"\bcrewai\b"),
    _t("AutoGen", r"\bautogen\b"),
    _t("Hugging Face", r"\bhugging\s?face\b"),
    _t("Pinecone", r"\bpinecone\b"),
    _t("Chroma", r"\bchroma(db)?\b"),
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
    _t("RAG", r"\brag\b|retrieval.augmented", r"\brag\b|retrieval|vector|embedding"),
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


def _present(term: SkillTerm, text: str) -> bool:
    return bool(term.appears.search(text))


def _supported(term: SkillTerm, support_text: str) -> bool:
    return bool(term.evidence.search(support_text))


def unsupported_claims(new_text: str, original_text: str, support_text: str) -> list[str]:
    """Terms a rewrite introduces that its paragraph did not already state and the resume does not
    support. Empty means nothing checkable was invented."""
    claims = []
    for term in SKILL_TERMS:
        if _present(term, new_text) and not _present(term, original_text) and not _supported(term, support_text):
            claims.append(term.name)
    return claims


def relevance(paragraph_text: str, posting_text: str) -> int:
    """How many vocabulary terms the posting names that this paragraph already shows (by the looser
    evidence pattern). Used to offer the model the bullets that have something to reword toward."""
    return sum(
        1 for term in SKILL_TERMS if _present(term, posting_text) and term.evidence.search(paragraph_text)
    )


def posting_terms(posting_text: str, support_text: str, *, limit: int = 12) -> tuple[list[str], list[str]]:
    """(supported, unsupported): the vocabulary terms the posting mentions, split by whether the
    resume supports them, most-mentioned first. The unsupported list is the honest gap list."""
    scored = []
    for term in SKILL_TERMS:
        hits = len(term.appears.findall(posting_text))
        if hits:
            scored.append((hits, term))
    scored.sort(key=lambda pair: -pair[0])
    supported = [t.name for _, t in scored if _supported(t, support_text)][:limit]
    unsupported = [t.name for _, t in scored if not _supported(t, support_text)][:limit]
    return supported, unsupported
