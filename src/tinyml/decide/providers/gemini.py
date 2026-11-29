"""Google Gemini through its REST API (generateContent). Key: GEMINI_API_KEY via config.secret().

Used for testing in two slots: as the LLM that writes text, and (with jev_stand_in = "gemini") in
Jev's place as the chooser. A response schema whose enum is the option list keeps choices inside the
options. Only column summaries and the user's sentence are sent; no tools are given.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from tinyml.config import DEFAULT_GEMINI_MODELS, AssistantSettings, secret
from tinyml.decide.providers.base import (
    ChoicePayload,
    ChoiceReply,
    CircuitBreaker,
    ProviderUnavailable,
    TextReply,
    build_choice_prompt,
    parse_reply,
)

KEY_ENV = "GEMINI_API_KEY"
BASE_URL = "https://generativelanguage.googleapis.com/v1beta"
SYSTEM = (
    "You help a no-code TinyML tool used by hardware engineers who are not ML experts. "
    "Be brief and plain. Never invent measurements: only repeat numbers that appear in the facts you are given."
)
DECLINED = {"SAFETY", "RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "IMAGE_SAFETY"}
_breaker = CircuitBreaker()


def _choice_schema(options: list[str]) -> dict[str, Any]:
    return {
        "type": "OBJECT",
        "properties": {
            "choice": {"type": "STRING", "format": "enum", "enum": options},
            "confidence": {"type": "NUMBER"},
            "follow_up": {"type": "STRING"},
        },
        "required": ["choice", "confidence", "follow_up"],
    }


class GeminiProvider:
    name = "gemini"

    def __init__(self, settings: AssistantSettings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        self._transport = transport  # tests pass httpx.MockTransport

    def model(self, task: str) -> str:
        return self.settings.gemini_models.get(task) or DEFAULT_GEMINI_MODELS[task]

    def version(self, task: str = "follow_up") -> str:
        return f"gemini {self.model(task)}"

    def configured(self) -> bool:
        return bool(secret(KEY_ENV))

    def available(self) -> bool:
        return self.configured() and _breaker.allow()

    def status(self) -> dict[str, Any]:
        return {
            "configured": self.configured(),
            "key_present": bool(secret(KEY_ENV)),
            "models": {task: self.model(task) for task in DEFAULT_GEMINI_MODELS},
            "circuit": _breaker.state,
            "last_error": _breaker.last_error,
        }

    def _call(self, task: str, prompt: str, max_tokens: int, schema: dict[str, Any] | None = None) -> tuple[str, int]:
        key = secret(KEY_ENV)
        if not key:
            raise ProviderUnavailable(f"{KEY_ENV} is not set")
        if not _breaker.allow():
            raise ProviderUnavailable("the Gemini API failed several times in a row; paused for a few minutes")
        config: dict[str, Any] = {"maxOutputTokens": max_tokens}
        if schema:
            config |= {"responseMimeType": "application/json", "responseSchema": schema}
        body = {
            "systemInstruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": config,
        }
        url = f"{BASE_URL}/models/{self.model(task)}:generateContent"
        started = time.monotonic()
        resp: httpx.Response | None = None
        problem = ""
        with httpx.Client(timeout=float(self.settings.choice_timeout_s), transport=self._transport) as client:
            for _attempt in range(2):  # one retry, only for network errors, 429 and 5xx
                try:
                    resp = client.post(url, json=body, headers={"x-goog-api-key": key})
                except httpx.TransportError as exc:
                    resp, problem = None, f"network error: {type(exc).__name__}"
                    continue
                if resp.status_code == 429 or resp.status_code >= 500:
                    problem = f"HTTP {resp.status_code}"
                    continue
                break
        if resp is None or resp.status_code >= 400:
            problem = problem if resp is None else f"HTTP {resp.status_code}{_error_message(resp)}"
            _breaker.failure(problem[:200])
            raise ProviderUnavailable(f"Gemini call failed ({problem})")
        try:
            data = resp.json()
        except ValueError as exc:
            _breaker.failure("reply was not JSON")
            raise ProviderUnavailable("Gemini reply was not JSON") from exc
        _breaker.success()
        latency = int((time.monotonic() - started) * 1000)
        if (data.get("promptFeedback") or {}).get("blockReason"):
            raise ProviderUnavailable("Gemini declined this request")
        candidates = data.get("candidates") or []
        if not candidates:
            raise ProviderUnavailable("Gemini returned no answer")
        if candidates[0].get("finishReason") in DECLINED:
            raise ProviderUnavailable("Gemini declined this request")
        parts = (candidates[0].get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        return text, latency

    def write(self, prompt: str, task: str = "follow_up", max_tokens: int = 400) -> TextReply:
        text, latency = self._call(task, prompt, max_tokens)
        return TextReply(text.strip(), self.version(task), latency)

    def choose(self, payload: ChoicePayload) -> ChoiceReply:
        text, latency = self._call("choose", build_choice_prompt(payload), 1024, _choice_schema(payload.options))
        choice, confidence, follow_up = parse_reply(text, payload.options)
        return ChoiceReply(choice, confidence, self.version("choose"), follow_up, latency, text[:2000])


def _error_message(resp: httpx.Response) -> str:
    try:
        message = resp.json().get("error", {}).get("message", "")
    except (ValueError, AttributeError):
        return ""
    return f": {message[:200]}" if message else ""


def breaker() -> CircuitBreaker:
    return _breaker
