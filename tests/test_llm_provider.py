"""Ollama adapter tests against httpx.MockTransport - no real Ollama needed."""

from __future__ import annotations

import json

import httpx
import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel

from api.app import create_app
from jobs.extract import PROMPT_VERSION, JobExtraction, extract_job
from llm_provider import (
    LLMBadResponse,
    LLMModelNotFound,
    LLMTimeout,
    LLMUnavailable,
    OllamaProvider,
    StructuredResult,
)
from services.settings import Settings


class Pong(BaseModel):
    answer: str


def _provider(handler, **kw) -> OllamaProvider:
    http = httpx.Client(transport=httpx.MockTransport(handler))
    return OllamaProvider(host="http://ollama.test", model="qwen-test", http_client=http, **kw)


def _chat_reply(content: str) -> httpx.Response:
    return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})


def test_request_shape_and_result_metadata():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return _chat_reply('{"answer": "pong"}')

    result = _provider(handler).generate_structured(system="sys", prompt="ping", schema=Pong, prompt_version="t-v1")

    assert isinstance(result, StructuredResult)
    assert result.parsed == Pong(answer="pong")
    assert (result.provider, result.model, result.prompt_version) == ("ollama", "qwen-test", "t-v1")
    body = seen["body"]
    assert seen["url"] == "http://ollama.test/api/chat"
    assert body["model"] == "qwen-test" and body["stream"] is False and body["think"] is False
    assert body["format"] == Pong.model_json_schema()
    assert body["options"]["temperature"] == 0
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


def test_optional_fields_are_sent_as_required_plain_strings_and_blanks_come_back_as_none():
    seen = {}

    def handler(request):
        seen["format"] = json.loads(request.content)["format"]
        return _chat_reply(
            json.dumps(
                {
                    "job_title": "Data Engineer", "company_name": "Acme Ltd", "is_agency_posting": False,
                    "agency_name": "", "client_name": "  ", "recruiter_name": "", "recruiter_contact": "",
                    "location": "Leeds", "salary_raw": "£55k", "employer_name_for_sponsor_check": "",
                }
            )
        )

    result = _provider(handler).generate_structured(
        system="s", prompt="p", schema=JobExtraction, prompt_version="v"
    )

    wire = seen["format"]
    assert "anyOf" not in json.dumps(wire)  # nullable unions are what made the model answer null
    assert set(wire["required"]) == set(JobExtraction.model_fields)
    extraction = result.parsed
    assert (extraction.company_name, extraction.location, extraction.salary_raw) == ("Acme Ltd", "Leeds", "£55k")
    # Blank -> None: an unstated employer must stay unset, never become "".
    assert extraction.client_name is None and extraction.employer_name_for_sponsor_check is None


def test_malformed_json_is_retried_then_succeeds():
    replies = iter(["not json at all", '{"answer": "ok"}'])
    result = _provider(lambda r: _chat_reply(next(replies))).generate_structured(
        system="s", prompt="p", schema=Pong, prompt_version="v"
    )
    assert result.parsed.answer == "ok"


@pytest.mark.parametrize("content", ["", "   ", "{not json", '{"wrong_field": 1}'])
def test_unusable_output_after_all_attempts_raises_bad_response(content):
    with pytest.raises(LLMBadResponse, match="after 2 attempts"):
        _provider(lambda r: _chat_reply(content)).generate_structured(
            system="s", prompt="p", schema=Pong, prompt_version="v"
        )


def test_timeout_maps_to_llm_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(LLMTimeout, match="OLLAMA_TIMEOUT_S"):
        _provider(handler).generate_structured(system="s", prompt="p", schema=Pong, prompt_version="v")


def test_connection_refused_maps_to_unavailable_with_retry_hint():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(LLMUnavailable, match="Start Ollama") as exc_info:
        _provider(handler).generate_structured(system="s", prompt="p", schema=Pong, prompt_version="v")
    assert exc_info.value.retryable is True


def test_missing_model_maps_to_model_not_found():
    with pytest.raises(LLMModelNotFound, match="ollama list"):
        _provider(lambda r: httpx.Response(404, json={"error": "model not found"})).generate_structured(
            system="s", prompt="p", schema=Pong, prompt_version="v"
        )


def test_status_reports_reachable_installed_missing_and_down():
    tags = httpx.Response(200, json={"models": [{"name": "qwen-test"}, {"name": "other:1b"}]})
    assert _provider(lambda r: tags).status()["model_installed"] is True

    missing = _provider(lambda r: httpx.Response(200, json={"models": [{"name": "other:1b"}]})).status()
    assert missing["reachable"] is True and missing["model_installed"] is False and "other:1b" in missing["hint"]

    def down(request):
        raise httpx.ConnectError("refused", request=request)

    status = _provider(down).status()
    assert status["reachable"] is False and "Start Ollama" in status["hint"]


def test_extract_job_uses_provider_and_passes_prompt_version():
    expected = JobExtraction(job_title="ML Engineer", is_agency_posting=True, agency_name="Recruit Ltd")
    seen = {}

    class Fake:
        name, model = "fake", "fake-1"

        def generate_structured(self, *, system, prompt, schema, prompt_version):
            seen.update(prompt=prompt, schema=schema, version=prompt_version)
            return StructuredResult(expected, "fake", "fake-1", prompt_version)

    assert extract_job("posting text", provider=Fake()) == expected
    assert seen == {"prompt": "posting text", "schema": JobExtraction, "version": PROMPT_VERSION}


def test_extract_job_translates_provider_failure_to_system_exit_with_cause():
    class Down:
        name, model = "fake", "fake-1"

        def generate_structured(self, **kw):
            raise LLMUnavailable("Cannot reach Ollama at http://x. Start Ollama, or set OLLAMA_HOST, then retry.")

    with pytest.raises(SystemExit, match="Job extraction failed: Cannot reach Ollama") as exc_info:
        extract_job("posting", provider=Down())
    assert isinstance(exc_info.value.__cause__, LLMUnavailable)


def test_api_llm_status_endpoint_never_errors_when_ollama_is_down(tmp_path, monkeypatch):
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:1")  # nothing listens on port 1
    client = TestClient(create_app(Settings.for_directory(tmp_path)))
    body = client.get("/api/llm/status").json()
    assert body["reachable"] is False and "Start Ollama" in body["hint"]
