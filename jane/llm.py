"""LLM backends. Standard library only (urllib), streaming, no SDK needed.

OllamaBackend       -> local models via Ollama's native API (/api/chat)
OpenAICompatBackend -> OpenAI, LM Studio, llama.cpp `llama-server`, vLLM, ...
Both expose: chat(model, messages, ...) -> iterator of text chunks.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Iterator


class LLMError(Exception):
    """Any backend failure, with a message that is safe to show the user."""


def _open(url: str, payload: dict | None, headers: dict, timeout: float):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if data else "GET")
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", "replace")
        try:
            body = json.loads(body).get("error", body)
            body = body.get("message", body) if isinstance(body, dict) else body
        except ValueError:
            pass
        raise LLMError("HTTP %d: %s" % (exc.code, body)) from exc
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        raise LLMError("Cannot reach %s (%s)" % (url, getattr(exc, "reason", exc))) from exc


class OllamaBackend:
    name = "ollama"

    def __init__(self, host: str, timeout: float = 300):
        self.host = host.rstrip("/")
        self.timeout = timeout

    def _url(self, path: str) -> str:
        return self.host + path

    def is_up(self) -> bool:
        try:
            _open(self._url("/api/version"), None, {}, 3).close()
            return True
        except LLMError:
            return False

    def list_models(self) -> list[str]:
        with _open(self._url("/api/tags"), None, {}, 10) as resp:
            return [m["name"] for m in json.load(resp).get("models", [])]

    def has_model(self, tag: str) -> bool:
        have = self.list_models()
        return tag in have or (":" not in tag and tag + ":latest" in have)

    def pull(self, tag: str) -> Iterator[str]:
        """Yield human-readable progress lines while downloading a model."""
        with _open(self._url("/api/pull"), {"model": tag, "stream": True}, {}, self.timeout) as resp:
            for raw in resp:
                msg = json.loads(raw)
                if "error" in msg:
                    raise LLMError(msg["error"])
                total, done = msg.get("total"), msg.get("completed")
                pct = " %d%%" % (100 * done // total) if total and done is not None else ""
                yield msg.get("status", "") + pct

    def chat(self, model: str, messages: list[dict], temperature: float = 0.7,
             num_ctx: int = 4096, think: bool = False) -> Iterator[str]:
        payload = {
            "model": model, "messages": messages, "stream": True, "think": think,
            "options": {"temperature": temperature, "num_ctx": num_ctx},
        }
        try:
            resp = _open(self._url("/api/chat"), payload, {}, self.timeout)
        except LLMError as exc:
            if "think" in str(exc).lower():          # model has no reasoning mode
                payload.pop("think")
                resp = _open(self._url("/api/chat"), payload, {}, self.timeout)
            elif "not found" in str(exc).lower():
                raise LLMError("Model '%s' is not installed. Run: /pull" % model) from exc
            else:
                raise
        with resp:
            for raw in resp:
                msg = json.loads(raw)
                if "error" in msg:
                    raise LLMError(msg["error"])
                text = msg.get("message", {}).get("content", "")  # 'thinking' is ignored
                if text:
                    yield text
                if msg.get("done"):
                    return


class OpenAICompatBackend:
    name = "openai"

    def __init__(self, base_url: str, api_key: str = "", timeout: float = 300):
        self.base = base_url.rstrip("/")
        self.key = api_key
        self.timeout = timeout

    def chat(self, model: str, messages: list[dict], temperature: float = 0.7,
             **_ignored) -> Iterator[str]:
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = "Bearer " + self.key
        payload = {"model": model, "messages": messages, "stream": True,
                   "temperature": temperature}
        with _open(self.base + "/chat/completions", payload, headers, self.timeout) as resp:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    return
                choices = json.loads(body).get("choices") or [{}]
                text = choices[0].get("delta", {}).get("content")
                if text:
                    yield text


def make_backend(cfg: dict, api_key: str = ""):
    if cfg["backend"] == "openai":
        return OpenAICompatBackend(cfg["openai_base_url"], api_key, cfg["request_timeout"])
    return OllamaBackend(cfg["ollama_host"], cfg["request_timeout"])
