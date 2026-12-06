"""Shared types for the two kinds of assistant.

A ChoiceProvider picks one option from a fixed list and says how sure it is (Jev's job).
A TextProvider writes free text: one follow-up question, an explanation, an answer (the LLM's job).
Neither ever produces a number that is shown to the user as a measurement.
"""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Protocol


class ProviderUnavailable(RuntimeError):
    pass


@dataclass
class ChoicePayload:
    decision_type: str
    question: str
    options: list[str]
    summary: dict[str, Any]
    use_case: str = ""
    examples: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class ChoiceReply:
    choice: str | None
    confidence: float
    version: str
    follow_up: str | None = None
    latency_ms: int | None = None
    raw: str = ""


@dataclass
class TextReply:
    text: str
    version: str
    latency_ms: int | None = None


class ChoiceProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def choose(self, payload: ChoicePayload) -> ChoiceReply: ...


class TextProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def write(self, prompt: str, task: str = "follow_up", max_tokens: int = 400) -> TextReply: ...


class CircuitBreaker:
    """After `threshold` failures in a row, skip the provider for `cooldown_s` so one dead service
    cannot stall every decision in a project."""

    def __init__(self, threshold: int = 3, cooldown_s: float = 300.0):
        self.threshold = threshold
        self.cooldown_s = cooldown_s
        self._failures = 0
        self._opened_at: float | None = None
        self.last_error: str | None = None
        self._lock = threading.Lock()

    def allow(self) -> bool:
        with self._lock:
            if self._opened_at is None:
                return True
            if time.monotonic() - self._opened_at >= self.cooldown_s:
                self._opened_at = None
                self._failures = 0
                return True
            return False

    def success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = None
            self.last_error = None

    def failure(self, reason: str = "") -> None:
        with self._lock:
            self._failures += 1
            self.last_error = reason or self.last_error
            if self._failures >= self.threshold:
                self._opened_at = time.monotonic()

    @property
    def state(self) -> str:
        return "closed" if self.allow() else "open"

    def reset(self) -> None:
        self.success()


def build_choice_prompt(payload: ChoicePayload) -> str:
    lines = [
        "You are helping a no-code TinyML tool make one fixed-choice decision.",
        f"Decision type: {payload.decision_type}",
        f"Question: {payload.question}",
        f"User's use case: {payload.use_case or '(not given)'}",
        "Facts the tool computed (summaries only, no raw data):",
        json.dumps(payload.summary, indent=2, default=str, sort_keys=True),
        f"Options (pick exactly one): {json.dumps(payload.options)}",
    ]
    if payload.examples:
        lines.append("Past decisions of this type that users corrected (most similar first):")
        for ex in payload.examples:
            said = f"said={ex['use_case']!r} " if ex.get("use_case") else ""
            lines.append(f"- {said}facts={json.dumps(ex['summary'], default=str, sort_keys=True)} "
                         f"-> user chose {ex['final_choice']!r}")
    lines += [
        "Reply with only a JSON object, no prose:",
        '{"choice": "<one option>", "confidence": <0..1>, "follow_up": "<one short plain-English question '
        'for the user if you are unsure, else null>"}',
    ]
    return "\n".join(lines)


def build_follow_up_prompt(payload: ChoicePayload, best_guess: str | None) -> str:
    return "\n".join([
        "A no-code TinyML tool is unsure about one decision and needs to ask its user ONE short question.",
        "The user is a hardware engineer, not an ML expert: no ML terms (window, feature, quantization, model).",
        f"What the tool needs to decide: {payload.question}",
        f"Possible answers: {json.dumps(payload.options)}",
        f"Current best guess: {best_guess or '(none)'}",
        f"User's own description: {payload.use_case or '(not given)'}",
        "Facts the tool computed:",
        json.dumps(payload.summary, indent=2, default=str, sort_keys=True),
        "Reply with only the question, one sentence, ending in a question mark. Do not include any numbers "
        "that are not in the facts above.",
    ])


def parse_reply(text: str, options: list[str]) -> tuple[str | None, float, str | None]:
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        return None, 0.0, None
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError:
        return None, 0.0, None
    choice = data.get("choice")
    if choice not in options:
        choice = None
    try:
        confidence = float(data.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    follow_up = str(data.get("follow_up") or "").strip() or None
    if follow_up and follow_up.lower() in {"null", "none", "n/a", "no"}:
        follow_up = None  # some models write the word instead of leaving the field empty
    return choice, max(0.0, min(1.0, confidence)), follow_up


def clean_question(text: str) -> str | None:
    """Keep the first sentence that ends in a question mark; reject anything else."""
    text = text.strip().strip('"').strip()
    match = re.search(r"[^?\n]{5,300}\?", text)
    return match.group(0).strip() if match else None
