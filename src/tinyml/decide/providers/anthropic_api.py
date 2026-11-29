"""Claude through the Anthropic API (official `anthropic` SDK). Key: ANTHROPIC_API_KEY via config.secret().

Writes text (one follow-up question, an explanation, a package answer). When Jev is off and
llm_as_chooser is on, it may also pick an option; a JSON schema whose enum is the option list keeps the
answer inside the options, and its self-reported confidence must clear a higher bar in decide().
No tools are given, so the model cannot read files or reach anything else.
"""

from __future__ import annotations

import time
from typing import Any

from tinyml.config import DEFAULT_ANTHROPIC_MODELS, AssistantSettings, secret
from tinyml.decide.providers.base import (
    ChoicePayload,
    ChoiceReply,
    CircuitBreaker,
    ProviderUnavailable,
    TextReply,
    build_choice_prompt,
    parse_reply,
)

KEY_ENV = "ANTHROPIC_API_KEY"
SYSTEM = (
    "You help a no-code TinyML tool used by hardware engineers who are not ML experts. "
    "Be brief and plain. Never invent measurements: only repeat numbers that appear in the facts you are given."
)
_breaker = CircuitBreaker()


def _sdk_installed() -> bool:
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def _choice_schema(options: list[str]) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": {
            "choice": {"type": "string", "enum": options},
            "confidence": {"type": "number"},
            "follow_up": {"type": "string", "description": "one short question for the user if unsure, else empty"},
        },
        "required": ["choice", "confidence", "follow_up"],
        "additionalProperties": False,
    }


class AnthropicProvider:
    name = "anthropic_api"

    def __init__(self, settings: AssistantSettings, client: Any = None):
        self.settings = settings
        self._client = client  # tests pass a fake with .messages.create

    def model(self, task: str) -> str:
        return self.settings.anthropic_models.get(task) or DEFAULT_ANTHROPIC_MODELS[task]

    def version(self, task: str = "follow_up") -> str:
        return f"anthropic {self.model(task)}"

    def configured(self) -> bool:
        return self._client is not None or (_sdk_installed() and bool(secret(KEY_ENV)))

    def available(self) -> bool:
        return self.configured() and _breaker.allow()

    def status(self) -> dict[str, Any]:
        return {
            "configured": self.configured(),
            "sdk_installed": _sdk_installed(),
            "key_present": bool(secret(KEY_ENV)),
            "models": {task: self.model(task) for task in DEFAULT_ANTHROPIC_MODELS},
            "circuit": _breaker.state,
            "last_error": _breaker.last_error,
        }

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        try:
            import anthropic
        except ImportError as exc:
            raise ProviderUnavailable("the 'anthropic' package is not installed") from exc
        key = secret(KEY_ENV)
        if not key:
            raise ProviderUnavailable(f"{KEY_ENV} is not set")
        self._client = anthropic.Anthropic(api_key=key, timeout=float(self.settings.choice_timeout_s), max_retries=1)
        return self._client

    def _call(self, task: str, prompt: str, max_tokens: int, **extra: Any) -> tuple[str, int]:
        if not _breaker.allow():
            raise ProviderUnavailable("the Claude API failed several times in a row; paused for a few minutes")
        client = self._get_client()
        started = time.monotonic()
        try:
            msg = client.messages.create(
                model=self.model(task),
                max_tokens=max_tokens,
                system=SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                **extra,
            )
        except Exception as exc:  # anthropic.APIError and its subclasses; the SDK may not be importable here
            if not _is_api_error(exc):
                raise
            _breaker.failure(type(exc).__name__)
            raise ProviderUnavailable(f"Claude API error: {type(exc).__name__}") from exc
        latency = int((time.monotonic() - started) * 1000)
        if msg.stop_reason == "refusal":
            _breaker.success()  # the service is up; it declined this one request
            raise ProviderUnavailable("Claude declined to answer this request")
        _breaker.success()
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        return text, latency

    def write(self, prompt: str, task: str = "follow_up", max_tokens: int = 400) -> TextReply:
        text, latency = self._call(task, prompt, max_tokens)
        return TextReply(text.strip(), self.version(task), latency)

    def choose(self, payload: ChoicePayload) -> ChoiceReply:
        text, latency = self._call(
            "choose", build_choice_prompt(payload), 300,
            output_config={"format": {"type": "json_schema", "schema": _choice_schema(payload.options)}},
        )
        choice, confidence, follow_up = parse_reply(text, payload.options)
        return ChoiceReply(choice, confidence, self.version("choose"), follow_up, latency, text[:2000])


def _is_api_error(exc: Exception) -> bool:
    try:
        import anthropic
    except ImportError:
        return False
    return isinstance(exc, anthropic.APIError)


def breaker() -> CircuitBreaker:
    return _breaker

