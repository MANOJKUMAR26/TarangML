"""Jev (TypeSafe): picks one option from a fixed list and returns a calibrated confidence.

Only column summaries and the user's sentence are sent, never raw rows. The version is pinned in
settings; a floating alias such as "jev-latest" is refused, so the decision log stays a fair test set.

Contract: TypeSafe's own schema at https://api.typesafe.ai/openapi.json (API version 0.2.0).
POST /v1/systemone with Authorization: Bearer <key> and {model, state, questions}. One "choice"
question whose criteria are the options; the answer carries choice, confidence and probabilities.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from tinyml.config import AssistantSettings, is_pinned, secret
from tinyml.decide.providers.base import ChoicePayload, ChoiceReply, CircuitBreaker, ProviderUnavailable

KEY_ENV = "TYPESAFE_API_KEY"
CHOOSE_PATH = "/v1/systemone"
QUESTION = "decision"
_breaker = CircuitBreaker()


def _to_request(payload: ChoicePayload, model: str) -> dict[str, Any]:
    """One choice question. state holds what the question refers to: the use case, the facts code
    computed, and up to three past decisions people settled, as worked examples."""
    state: dict[str, Any] = {"use_case": payload.use_case, "facts": payload.summary}
    if payload.examples:
        state["past_decisions"] = [
            {"use_case": ex.get("use_case"), "facts": ex.get("summary"), "answer": ex.get("final_choice")}
            for ex in payload.examples
        ]
    return {
        "model": model,
        "state": state,
        "questions": {QUESTION: {
            "type": "choice",
            "instructions": payload.question,
            "criteria": {option: None for option in payload.options},
        }},
    }


def _from_response(data: Any, options: list[str], model: str) -> tuple[str | None, float, str]:
    """Anything outside the options, or a missing or malformed answer, counts as no answer."""
    if not isinstance(data, dict):
        return None, 0.0, model
    version = str(data.get("model") or model)
    answer = (data.get("answers") or {}).get(QUESTION)
    if not isinstance(answer, dict) or answer.get("type") != "choice":
        return None, 0.0, version
    choice = answer.get("choice")
    if choice not in options:
        return None, 0.0, version
    try:
        confidence = max(0.0, min(1.0, float(answer.get("confidence", 0.0))))
    except (TypeError, ValueError):
        confidence = 0.0
    return choice, confidence, version


class JevProvider:
    name = "jev"

    def __init__(self, settings: AssistantSettings | None = None, transport: httpx.BaseTransport | None = None):
        self.settings = settings or AssistantSettings()
        self._transport = transport  # tests pass httpx.MockTransport

    def configured(self) -> bool:
        s = self.settings
        return bool(s.jev_enabled and s.jev_base_url and is_pinned(s.jev_model) and secret(KEY_ENV))

    def available(self) -> bool:
        return self.configured() and _breaker.allow()

    def version(self) -> str:
        return f"jev {self.settings.jev_model}" if self.settings.jev_model else "jev (not configured)"

    def status(self) -> dict[str, Any]:
        s = self.settings
        return {
            "enabled": s.jev_enabled,
            "configured": self.configured(),
            "key_present": bool(secret(KEY_ENV)),
            "base_url": s.jev_base_url or None,
            "model": s.jev_model or None,
            "pinned": is_pinned(s.jev_model),
            "circuit": _breaker.state,
            "last_error": _breaker.last_error,
        }

    def choose(self, payload: ChoicePayload) -> ChoiceReply:
        if not self.configured():
            raise ProviderUnavailable("Jev is not configured")
        if not _breaker.allow():
            raise ProviderUnavailable("Jev failed several times in a row; paused for a few minutes")
        model = self.settings.jev_model
        url = self.settings.jev_base_url.rstrip("/") + CHOOSE_PATH
        headers = {"Authorization": f"Bearer {secret(KEY_ENV)}"}
        started = time.monotonic()
        resp: httpx.Response | None = None
        problem = ""
        with httpx.Client(timeout=self.settings.jev_timeout_s, transport=self._transport) as client:
            for _attempt in range(2):  # one retry, only for network errors, 429 and 5xx (529 = overloaded)
                try:
                    resp = client.post(url, json=_to_request(payload, model), headers=headers)
                except httpx.TransportError as exc:
                    resp, problem = None, f"network error: {type(exc).__name__}"
                    continue
                if resp.status_code == 429 or resp.status_code >= 500:
                    problem = f"HTTP {resp.status_code}"
                    continue
                break
        if resp is None or resp.status_code >= 400:
            if resp is not None:
                problem = f"HTTP {resp.status_code}" + (" (TypeSafe rejected the API key)"
                                                        if resp.status_code in (401, 403) else "")
            _breaker.failure(problem)
            raise ProviderUnavailable(f"Jev call failed ({problem})")
        try:
            data = resp.json()
        except ValueError as exc:
            _breaker.failure("reply was not JSON")
            raise ProviderUnavailable("Jev reply was not JSON") from exc
        _breaker.success()
        choice, confidence, version = _from_response(data, payload.options, model)
        latency = int((time.monotonic() - started) * 1000)
        return ChoiceReply(choice, confidence, f"jev {version}", latency_ms=latency, raw=resp.text[:2000])


def breaker() -> CircuitBreaker:
    return _breaker
