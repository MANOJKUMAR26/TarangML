"""Claude through tools the team already has: Claude Code headless (`claude -p`) or Claude chat by copy and paste."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import time
from functools import lru_cache
from typing import Any

from tinyml.config import AssistantSettings
from tinyml.decide.providers.base import (
    ChoicePayload,
    ChoiceReply,
    CircuitBreaker,
    ProviderUnavailable,
    TextReply,
    build_choice_prompt,
    parse_reply,
)

_breaker = CircuitBreaker()


@lru_cache(maxsize=4)
def _claude_version(command: str) -> str:
    try:
        out = subprocess.run([command, "--version"], capture_output=True, text=True, timeout=20)
        return (out.stdout or out.stderr).strip().splitlines()[0]
    except (OSError, subprocess.SubprocessError, IndexError):
        return "unknown"


class ClaudeCodeProvider:
    """Runs `claude -p` with the user's own login."""

    name = "claude_code"

    def __init__(self, settings: AssistantSettings):
        self.settings = settings

    def available(self) -> bool:
        return shutil.which(self.settings.claude_command) is not None and _breaker.allow()

    def version(self) -> str:
        version = _claude_version(self.settings.claude_command)
        return f"{version} model={self.settings.claude_model or 'default'}"

    def configured(self) -> bool:
        return shutil.which(self.settings.claude_command) is not None

    def status(self) -> dict[str, Any]:
        found = self.configured()
        return {"configured": found, "version": self.version() if found else None,
                "circuit": _breaker.state, "last_error": _breaker.last_error}

    def run(self, prompt: str, cwd: str | None = None, tools: str | None = None,
            timeout_s: int | None = None) -> str:
        if shutil.which(self.settings.claude_command) is None:
            raise ProviderUnavailable(f"'{self.settings.claude_command}' is not on PATH")
        if not _breaker.allow():
            raise ProviderUnavailable("Claude Code failed several times in a row; paused for a few minutes")
        cmd = [self.settings.claude_command, "-p", prompt, "--output-format", "json"]
        if self.settings.claude_model:
            cmd += ["--model", self.settings.claude_model]
        if tools:
            cmd += ["--allowedTools", tools]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True,
                                 timeout=timeout_s or self.settings.timeout_s, cwd=cwd)
        except subprocess.TimeoutExpired as exc:
            _breaker.failure("timed out")
            raise ProviderUnavailable("Claude Code timed out") from exc
        if out.returncode != 0:
            _breaker.failure(f"exit code {out.returncode}")
            raise ProviderUnavailable(f"Claude Code failed: {out.stderr.strip()[:300]}")
        _breaker.success()
        try:
            payload = json.loads(out.stdout)
            return str(payload.get("result", ""))
        except json.JSONDecodeError:
            return out.stdout

    def _run_isolated(self, prompt: str) -> tuple[str, int]:
        """Judgement calls need no files: run in an empty folder so nothing on disk is in reach."""
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="tinyml-claude-") as empty:
            text = self.run(prompt, cwd=empty, timeout_s=self.settings.choice_timeout_s)
        return text, int((time.monotonic() - started) * 1000)

    def choose(self, payload: ChoicePayload) -> ChoiceReply:
        text, latency = self._run_isolated(build_choice_prompt(payload))
        choice, confidence, follow_up = parse_reply(text, payload.options)
        return ChoiceReply(choice, confidence, self.version(), follow_up, latency, text)

    def write(self, prompt: str, task: str = "follow_up", max_tokens: int = 400) -> TextReply:
        text, latency = self._run_isolated(prompt)
        return TextReply(text.strip(), self.version(), latency)


class ClaudeChatProvider:
    """Copy-and-paste with Claude chat. The UI or CLI shows the prompt; the user pastes the reply."""

    name = "claude_chat"

    def available(self) -> bool:
        return True

    def version(self) -> str:
        return "claude-chat (manual)"

    def status(self) -> dict[str, Any]:
        return {"configured": True, "manual": True}


def breaker_state() -> str:
    return _breaker.state


def breaker() -> CircuitBreaker:
    return _breaker
