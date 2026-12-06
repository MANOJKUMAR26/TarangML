"""decide(question, options): the one door every judgement call goes through.

Escalation order (PRD section 5):
  1. rules and recipe defaults, plus rules learned from repeated corrections (data decisions only)
  2. Jev picks an option with a calibrated confidence
  3. the LLM, only below the cut-off: with Jev present it only writes one plain follow-up question;
     without Jev it may pick, but its self-reported confidence must clear a higher bar
  4. the user
Every decision is logged, without raw sensor data.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from tinyml.config import Settings, load_settings
from tinyml.decide.providers import (
    ChoicePayload,
    ClaudeChatProvider,
    ProviderUnavailable,
    build_choice_prompt,
    build_follow_up_prompt,
    choice_provider,
    clean_question,
    parse_reply,
    text_provider,
)
from tinyml.store.db import Store

LEARN_AFTER = 3  # identical user corrections before a correction becomes a fixed rule

# Decisions read from the user's own sentence. The right answer depends on the words, so a past
# correction for one project must never become a rule for the next one.
TEXT_DECISIONS = {"recipe", "task", "connectivity", "power", "priority"}
# Decisions about the shape of the data, where the same facts mean the same answer.
LEARNABLE = {"column_role", "normal_label"}


@dataclass
class Question:
    type: str
    key: str
    text: str
    options: list[str]
    summary: dict[str, Any] = field(default_factory=dict)
    use_case: str = ""
    fingerprint: str | None = None  # what learned rules match on; defaults to key


@dataclass
class Answer:
    choice: str
    confidence: float
    source: str
    needs_user: bool = False
    follow_up: str | None = None
    prompt: str | None = None
    decision_id: int | None = None

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


# Interactive hook used by the CLI: receives (question, best guess, prompt-for-chat) and returns a choice.
AskUser = Callable[[Question, "Answer", str | None], str | None]


def _words(text: str | None) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower().replace("_", " ")))


class Decider:
    def __init__(
        self,
        store: Store,
        project_id: str | None,
        settings: Settings | None = None,
        ask_user: AskUser | None = None,
    ):
        self.store = store
        self.project_id = project_id
        self.settings = settings or load_settings()
        self.ask_user = ask_user
        self.jev = choice_provider(self.settings.assistant)  # Jev, or a stand-in while testing
        self.llm = text_provider(self.settings.assistant)  # None when off or claude_chat

    def cutoff(self, decision_type: str) -> float:
        return self.settings.assistant.cutoffs.get(decision_type, 0.7)

    def choice_bar(self, decision_type: str, provider_name: str | None = None) -> float:
        """Confidence an assistant's pick must reach to settle a decision. Only Jev's confidence is
        calibrated; a stand-in or an LLM reports its own, so it must clear a higher bar."""
        cutoff = self.cutoff(decision_type)
        if (provider_name or self.jev.name) == "jev":
            return cutoff
        return min(0.99, cutoff + self.settings.assistant.llm_choice_margin)

    def decide(self, q: Question, guess: tuple[str, float] | None) -> Answer:
        cutoff = self.cutoff(q.type)
        if q.type in LEARNABLE:
            learned = self.store.learned_rule(q.type, q.fingerprint or q.key)
            if learned and learned["choice"] in q.options:
                return self._log(q, Answer(learned["choice"], 0.95, "learned_rule"), final=True)

        best = Answer(guess[0], guess[1], "rules") if guess else Answer(q.options[0], 0.0, "default")
        if best.confidence >= cutoff:
            return self._log(q, best, final=True)

        provider = self.settings.assistant.provider
        payload = ChoicePayload(q.type, q.text, q.options, q.summary, q.use_case, self._similar_examples(q))
        versions: list[str] = []
        latency = 0

        if self.jev.available():
            try:
                reply = self.jev.choose(payload)
                versions.append(reply.version)
                latency += reply.latency_ms or 0
                if reply.choice and reply.confidence >= self.choice_bar(q.type):
                    ans = Answer(reply.choice, reply.confidence, self.jev.name)
                    return self._log(q, ans, versions, latency, final=True)
                if reply.choice and reply.confidence > best.confidence:
                    best = Answer(reply.choice, reply.confidence, self.jev.name)
            except ProviderUnavailable as exc:
                versions.append(f"{self.jev.name} unavailable: {exc}")
            if self.llm is not None:
                best.follow_up, extra = self._follow_up(payload, best.choice, versions)
                latency += extra
        elif self.llm is not None and self.settings.assistant.llm_as_chooser:
            try:
                reply = self.llm.choose(payload)
                versions.append(reply.version)
                latency += reply.latency_ms or 0
                bar = self.choice_bar(q.type, self.llm.name)
                if reply.choice:
                    candidate = Answer(reply.choice, reply.confidence, self.llm.name, follow_up=reply.follow_up)
                    if reply.confidence >= bar:
                        return self._log(q, candidate, versions, latency, final=True)
                    if reply.confidence > best.confidence:
                        best = candidate
                if reply.follow_up:
                    best.follow_up = clean_question(reply.follow_up)
            except ProviderUnavailable as exc:
                versions.append(f"{self.llm.name} unavailable: {exc}")
        elif self.llm is not None:
            best.follow_up, extra = self._follow_up(payload, best.choice, versions)
            latency += extra

        prompt = build_choice_prompt(payload) if provider == "claude_chat" else None
        if provider == "claude_chat":
            versions.append(ClaudeChatProvider().version())

        if self.ask_user:
            reply_text = self.ask_user(q, best, prompt)
            if reply_text:
                if provider == "claude_chat" and reply_text.strip().startswith("{"):
                    choice, confidence, follow_up = parse_reply(reply_text, q.options)
                    if choice:
                        ans = Answer(choice, confidence, "claude_chat", follow_up=follow_up)
                        return self._log(q, ans, versions, latency, final=True)
                if reply_text in q.options:
                    logged = self._log(q, best, versions, latency, final=False)
                    self.record_user_choice(logged.decision_id, reply_text)  # type: ignore[arg-type]
                    return Answer(reply_text, 1.0, "user", decision_id=logged.decision_id)

        best.needs_user = True
        best.prompt = prompt
        return self._log(q, best, versions, latency, final=False)

    def _follow_up(self, payload: ChoicePayload, guess: str | None, versions: list[str]) -> tuple[str | None, int]:
        if self.llm is None:
            return None, 0
        try:
            reply = self.llm.write(build_follow_up_prompt(payload, guess))
        except ProviderUnavailable as exc:
            versions.append(f"follow-up unavailable: {exc}")
            return None, 0
        versions.append(reply.version)
        return clean_question(reply.text), reply.latency_ms or 0

    def record_user_choice(self, decision_id: int, choice: str) -> None:
        """The user confirmed or overrode a decision. Repeated identical corrections to a data decision
        become rules; corrections to decisions read from the user's sentence are kept as examples only."""
        row = self.store.decision(decision_id)
        if row is None:
            return
        self.store.finalize_decision(decision_id, choice, "user")
        if row["answer"] == choice or row["decision_type"] not in LEARNABLE:
            return
        key = row.get("fingerprint") or row["decision_key"]
        # Count projects, not corrections: re-checking one dataset three times is one person's view, not three.
        projects = {
            d["project_id"] or f"decision:{d['id']}" for d in self.store.corrected_examples(row["decision_type"], limit=200)
            if (d.get("fingerprint") or d["decision_key"]) == key and d["final_choice"] == choice
        }
        if len(projects) >= LEARN_AFTER:
            self.store.upsert_learned_rule(row["decision_type"], key, choice, len(projects))

    def _similar_examples(self, q: Question, limit: int = 3) -> list[dict[str, Any]]:
        """Past corrections most like this question: by the user's words for sentence decisions,
        by the data fingerprint for data decisions."""
        if q.type in TEXT_DECISIONS:
            mine = _words(q.use_case)
            theirs = lambda ex: _words(ex.get("use_case"))  # noqa: E731
        else:
            mine = _words(q.fingerprint or q.key)
            theirs = lambda ex: _words(ex.get("fingerprint") or ex["decision_key"])  # noqa: E731
        if not mine:
            return []
        scored = []
        for ex in self.store.corrected_examples(q.type):
            other = theirs(ex)
            overlap = len(mine & other) / max(1, len(mine | other))
            if overlap > 0:
                scored.append((overlap, ex))
        scored.sort(key=lambda item: item[0], reverse=True)
        return [ex for _, ex in scored[:limit]]

    def _log(self, q: Question, ans: Answer, versions: list[str] | None = None, latency_ms: int = 0,
             final: bool = False) -> Answer:
        decision_id = self.store.log_decision({
            "project_id": self.project_id,
            "decision_type": q.type,
            "decision_key": q.key,
            "fingerprint": q.fingerprint,
            "question": q.text,
            "summary": q.summary,
            "use_case": q.use_case or None,
            "options": q.options,
            "answer": ans.choice,
            "confidence": ans.confidence,
            "source": ans.source,
            "provider_version": "; ".join(versions) if versions else None,
            "latency_ms": latency_ms or None,
            "follow_up": ans.follow_up,
            "final_choice": ans.choice if final else None,
            "final_source": ans.source if final else None,
        })
        ans.decision_id = decision_id
        return ans
