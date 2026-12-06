"""Paths and settings. Everything lives on the local machine."""

from __future__ import annotations

import json
import os
import tomllib
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent


def repo_root() -> Path:
    override = os.environ.get("TINYML_ROOT")
    if override:
        return Path(override).resolve()
    return PACKAGE_DIR.parents[1]


def workspace() -> Path:
    path = Path(os.environ.get("TINYML_HOME", repo_root() / "workspace")).resolve()
    path.mkdir(parents=True, exist_ok=True)
    return path


def recipes_dir() -> Path:
    return repo_root() / "recipes"


def catalog_path() -> Path:
    return repo_root() / "catalog" / "chips.yaml"


def firmware_dir() -> Path:
    return repo_root() / "firmware"


def ui_dir() -> Path:
    """The built web app. `ui/` holds its source; `npm --prefix ui run build` writes it here."""
    return repo_root() / "ui" / "dist"


def keys_dir() -> Path:
    path = Path(os.environ.get("TINYML_KEYS", Path.home() / ".tinyml" / "keys"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def secrets_path() -> Path:
    return Path(os.environ.get("TINYML_SECRETS", Path.home() / ".tinyml" / "secrets.toml"))


def secret(name: str) -> str | None:
    """An API key from the environment, else from ~/.tinyml/secrets.toml. Never stored in settings.json."""
    value = os.environ.get(name)
    if value:
        return value
    path = secrets_path()
    if not path.is_file():
        return None
    try:
        data = tomllib.loads(path.read_text())
    except (OSError, tomllib.TOMLDecodeError):
        return None
    value = data.get(name)
    return str(value) if value else None


LLM_PROVIDERS = ("off", "anthropic_api", "gemini_api", "claude_code", "claude_chat")
JEV_STAND_INS = ("", "gemini")
DEFAULT_ANTHROPIC_MODELS = {
    "choose": "claude-haiku-5-5",
    "follow_up": "claude-haiku-5-5",
    "explain": "claude-haiku-5-5",
    "qa": "claude-sonnet-5-5",
}
DEFAULT_GEMINI_MODELS = {
    "choose": "gemini-3.1-flash-lite",
    "follow_up": "gemini-3.1-flash-lite",
    "explain": "gemini-3.1-flash-lite",
    "qa": "gemini-3.1-flash-lite",
}
FLOATING_VERSIONS = {"", "latest", "stable", "default", "current"}


def is_pinned(version: str | None) -> bool:
    """A model or Jev version that cannot change under us without a settings change."""
    v = (version or "").strip().lower()
    return v not in FLOATING_VERSIONS and not v.endswith(("-latest", "-preview"))


@dataclass
class AssistantSettings:
    """Who answers a judgement call that the rules are unsure about.

    Jev (TypeSafe) picks from fixed options when jev_enabled. provider is the LLM that writes text:
    "off", "anthropic_api" (Claude API), "gemini_api" (Google Gemini API), "claude_code" (headless `claude -p`),
    or "claude_chat" (show a prompt to paste into Claude chat). Keys come from secret(), never from here.
    """

    provider: str = "off"
    jev_enabled: bool = False
    jev_base_url: str = "https://api.typesafe.ai"
    jev_model: str = ""  # a pinned version such as "jev-1.14.0", never "jev-latest" or "jev-preview"
    jev_timeout_s: float = 5.0
    anthropic_models: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_ANTHROPIC_MODELS))
    gemini_models: dict[str, str] = field(default_factory=lambda: dict(DEFAULT_GEMINI_MODELS))
    # For testing before Jev is available: "gemini" puts Gemini in Jev's slot. Its confidence is
    # self-reported, not calibrated, and decisions are logged as "gemini", never as "jev".
    jev_stand_in: str = ""
    # Without Jev, may the LLM pick an option (at a higher bar), or only write the follow-up question?
    llm_as_chooser: bool = True
    claude_command: str = "claude"
    claude_model: str | None = None
    timeout_s: int = 120
    choice_timeout_s: int = 45
    # An LLM's self-reported confidence is not calibrated, so it must clear a higher bar than Jev's.
    llm_choice_margin: float = 0.1
    cutoffs: dict[str, float] = field(
        default_factory=lambda: {
            "recipe": 0.6,
            "task": 0.6,
            "connectivity": 0.7,
            "power": 0.7,
            "priority": 0.6,
            "column_role": 0.75,
            "normal_label": 0.7,
            "issue_severity": 0.7,
            "starting_rung": 0.5,
        }
    )


@dataclass
class Settings:
    assistant: AssistantSettings = field(default_factory=AssistantSettings)
    seed: int = 42
    max_golden_windows: int = 32
    parallel_chip_builds: int = 2
    emulator_timeout_s: int = 300
    review_gates: bool = True  # each step waits until a person approves the previous step's review card

    @staticmethod
    def path() -> Path:
        return workspace() / "settings.json"

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2))


@lru_cache(maxsize=1)
def _cached_settings(mtime: float) -> Settings:
    raw = json.loads(Settings.path().read_text())
    raw_assistant = {k: v for k, v in raw.get("assistant", {}).items() if k in AssistantSettings.__dataclass_fields__}
    raw_assistant["anthropic_models"] = {**DEFAULT_ANTHROPIC_MODELS, **raw_assistant.get("anthropic_models", {})}
    raw_assistant["gemini_models"] = {**DEFAULT_GEMINI_MODELS, **raw_assistant.get("gemini_models", {})}
    assistant = AssistantSettings(**{**asdict(AssistantSettings()), **raw_assistant})
    rest = {k: v for k, v in raw.items() if k != "assistant" and k in Settings.__dataclass_fields__}
    return Settings(assistant=assistant, **rest)


def load_settings() -> Settings:
    path = Settings.path()
    if not path.exists():
        return Settings()
    return _cached_settings(path.stat().st_mtime)
