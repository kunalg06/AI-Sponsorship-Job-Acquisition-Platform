"""Ollama adapter over its local HTTP API (no SDK)."""

from __future__ import annotations

import json
import os
from typing import Optional

import httpx
from pydantic import ValidationError

from llm_provider.base import (
    LLMBadResponse,
    LLMModelNotFound,
    LLMTimeout,
    LLMUnavailable,
    StructuredResult,
    T,
)

DEFAULT_HOST = "http://127.0.0.1:11434"
# Verified installed locally (`ollama list`, 2026-11-27): a custom Qwen build.
DEFAULT_MODEL = "qwen-job-agent:latest"
# Measured on this machine (GTX 1660 Ti, 6 GB; the model spills to CPU): a
# structured extraction took 18s warm but up to ~105s after a model reload.
DEFAULT_TIMEOUT_S = 240.0
# Speed settings (measured on this machine, see docs/LOCAL_APP.md "Speed"):
# - num_ctx: the KV cache grows with the window, and on a 6 GB card every extra layer pushed to the
#   CPU costs several times the speed. 4096 holds a posting + a resume excerpt + the answer.
# - num_predict: hard cap on generated tokens, so a rambling or looping answer cannot run for minutes.
# - keep_alive: keep the model loaded between calls so the 10-15 s reload is paid once.
DEFAULT_NUM_CTX = 4096
DEFAULT_MAX_TOKENS = 2048
DEFAULT_KEEP_ALIVE = "30m"


def _flatten_nullable(node, nullable: set[str]):
    """Rewrite Pydantic's `anyOf: [<type>, null]` optionals as the plain type and
    require every property. Measured against the local Qwen models (2026-11-27):
    with nullable schemas under constrained decoding they returned `null` even
    for fields the text plainly stated (company, location, salary); with plain
    string fields the same prompt extracted them. Names of the rewritten
    properties are collected so blanks can be mapped back to None."""
    if isinstance(node, list):
        return [_flatten_nullable(n, nullable) for n in node]
    if not isinstance(node, dict):
        return node
    out = {}
    for key, value in node.items():
        if key == "properties" and isinstance(value, dict):
            props = {}
            for pname, pschema in value.items():
                branches = pschema.get("anyOf") if isinstance(pschema, dict) else None
                if branches and any(b.get("type") == "null" for b in branches):
                    non_null = [b for b in branches if b.get("type") != "null"]
                    if len(non_null) == 1 and non_null[0].get("type") == "string":
                        nullable.add(pname)
                        pschema = {**{k: v for k, v in pschema.items() if k not in ("anyOf", "default")}, **non_null[0]}
                props[pname] = _flatten_nullable(pschema, nullable)
            out["properties"] = props
            out["required"] = list(props)
        elif key == "required" and "properties" in node:
            continue  # replaced above
        elif key == "default":
            continue
        else:
            out[key] = _flatten_nullable(value, nullable)
    return out


def _blank_to_none(node, nullable: set[str]):
    if isinstance(node, list):
        return [_blank_to_none(n, nullable) for n in node]
    if isinstance(node, dict):
        return {
            k: (None if k in nullable and isinstance(v, str) and not v.strip() else _blank_to_none(v, nullable))
            for k, v in node.items()
        }
    return node


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        host: Optional[str] = None,
        model: Optional[str] = None,
        *,
        timeout_s: Optional[float] = None,
        max_attempts: int = 2,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.host = (host or os.environ.get("OLLAMA_HOST") or DEFAULT_HOST).rstrip("/")
        if not self.host.startswith("http"):
            self.host = f"http://{self.host}"  # OLLAMA_HOST is often a bare host:port
        self.model = model or os.environ.get("OLLAMA_MODEL") or DEFAULT_MODEL
        self.timeout_s = timeout_s or float(os.environ.get("OLLAMA_TIMEOUT_S", DEFAULT_TIMEOUT_S))
        self.max_attempts = max(1, max_attempts)
        self._http = http_client or httpx.Client(timeout=self.timeout_s)

    def _post_chat(self, payload: dict) -> str:
        try:
            resp = self._http.post(f"{self.host}/api/chat", json=payload)
        except httpx.TimeoutException as exc:
            raise LLMTimeout(
                f"Ollama did not answer within {self.timeout_s:.0f}s (model '{self.model}'). "
                "The model may still be loading - retry, or raise OLLAMA_TIMEOUT_S."
            ) from exc
        except httpx.TransportError as exc:
            raise LLMUnavailable(
                f"Cannot reach Ollama at {self.host}. Start Ollama, or set OLLAMA_HOST, then retry."
            ) from exc
        if resp.status_code == 404:
            raise LLMModelNotFound(
                f"Model '{self.model}' is not installed in Ollama. Run `ollama list`, then set OLLAMA_MODEL."
            )
        if resp.status_code >= 400:
            raise LLMUnavailable(f"Ollama returned HTTP {resp.status_code}: {resp.text[:200]}")
        try:
            return resp.json()["message"]["content"] or ""
        except (ValueError, KeyError, TypeError) as exc:
            raise LLMBadResponse("Ollama returned a response in an unexpected shape.") from exc

    def generate_structured(
        self, *, system: str, prompt: str, schema: type[T], prompt_version: str, max_tokens: Optional[int] = None
    ) -> StructuredResult[T]:
        nullable: set[str] = set()
        wire_schema = _flatten_nullable(schema.model_json_schema(), nullable)
        payload = {
            "model": self.model,
            "stream": False,
            "think": False,  # reasoning models otherwise spend the budget before emitting JSON
            "format": wire_schema,
            "keep_alive": os.environ.get("OLLAMA_KEEP_ALIVE", DEFAULT_KEEP_ALIVE),
            "options": {
                "temperature": 0,
                "num_ctx": int(os.environ.get("OLLAMA_NUM_CTX", DEFAULT_NUM_CTX)),
                "num_predict": max_tokens or DEFAULT_MAX_TOKENS,
            },
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": prompt},
            ],
        }
        last_problem = "empty response"
        for _ in range(self.max_attempts):
            content = self._post_chat(payload)
            if not content.strip():
                last_problem = "empty response"
                continue
            try:
                parsed = schema.model_validate(_blank_to_none(json.loads(content), nullable))
            except (ValidationError, ValueError) as exc:  # json.JSONDecodeError is a ValueError
                if isinstance(exc, ValueError) and not isinstance(exc, ValidationError):
                    last_problem = "output was not valid JSON"
                    continue
                last_problem = f"output did not match the expected schema ({exc.error_count()} problems)"
                continue
            return StructuredResult(parsed, self.name, self.model, prompt_version)
        raise LLMBadResponse(f"Model '{self.model}' gave unusable output after {self.max_attempts} attempts: {last_problem}.")

    def status(self) -> dict:
        """Reachability + whether the configured model is installed. Never raises."""
        info = {"provider": self.name, "host": self.host, "model": self.model}
        try:
            resp = self._http.get(f"{self.host}/api/tags", timeout=5)
            resp.raise_for_status()
            names = {m.get("name") for m in resp.json().get("models", [])}
        except (httpx.HTTPError, ValueError):
            return {**info, "reachable": False, "model_installed": False,
                    "hint": f"Ollama is not reachable at {self.host}. Start Ollama or set OLLAMA_HOST, then retry."}
        installed = self.model in names
        hint = None if installed else f"Model '{self.model}' is not installed. Set OLLAMA_MODEL to one of: {sorted(n for n in names if n)}"
        return {**info, "reachable": True, "model_installed": installed, "hint": hint}
