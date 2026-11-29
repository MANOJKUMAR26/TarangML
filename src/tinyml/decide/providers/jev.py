"""Jev (TypeSafe): picks one option from a fixed list and returns a calibrated confidence.

Only column summaries and the user's sentence are sent, never raw rows. The version is pinned in
settings; a floating alias such as "latest" is refused, so the decision log stays a fair test set.

UNCONFIRMED: the endpoint path and the request / response field names below are placeholders until
TypeSafe's API reference is in hand. They live only in CHOOSE_PATH, _to_request and _from_response.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from tinyml.config import AssistantSettings, is_pinned, secret
from tinyml.decide.providers.base import ChoicePayload, ChoiceReply, CircuitBreaker, ProviderUnavailable

KEY_ENV = "TYPESAFE_API_KEY"
CHOOSE_PATH = "/v1/choose"  # UNCONFIRMED
_breaker = CircuitBreaker()


def _to_request(payload: ChoicePayload, model: str) -> dict[str, Any]:
    """UNCONFIRMED field names."""
    return {
        "model": model,
        "task": payload.decision_type,
        "question": payload.question,
        "options": payload.options,
        "context": {"facts": payload.summary, "use_case": payload.use_case},
        "examples": [
            {"facts": ex.get("summary"), "use_case": ex.get("use_case"), "answer": ex.get("final_choice")}
            for ex in payload.examples
        ],
    }


def _from_response(data: Any, options: list[str], model: str) -> tuple[str | None, float, str]:
    """UNCONFIRMED field names. Anything outside the options counts as no answer."""
    if not isinstance(data, dict):
        return None, 0.0, model
    choice = data.get("choice")
    if choice not in options:
        choice = None
    try:
        confidence = max(0.0, min(1.0, float(data.get("confidence", 0.0))))
    except (TypeError, ValueError):
        confidence = 0.0
    version = str(data.get("model_version") or data.get("model") or model)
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
            for _attempt in range(2):  # one retry, only for network errors, 429 and 5xx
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
            problem = problem if resp is None else f"HTTP {resp.status_code}"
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
