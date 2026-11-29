from tinyml.config import AssistantSettings, is_pinned, secret
from tinyml.decide.providers.anthropic_api import AnthropicProvider
from tinyml.decide.providers.base import (
    ChoicePayload,
    ChoiceReply,
    CircuitBreaker,
    ProviderUnavailable,
    TextReply,
    build_choice_prompt,
    build_follow_up_prompt,
    clean_question,
    parse_reply,
)
from tinyml.decide.providers.claude_code import ClaudeChatProvider, ClaudeCodeProvider
from tinyml.decide.providers.gemini import GeminiProvider
from tinyml.decide.providers.jev import JevProvider


def text_provider(settings: AssistantSettings) -> AnthropicProvider | GeminiProvider | ClaudeCodeProvider | None:
    """The LLM that writes text (and, without Jev, may choose). None when off or copy-paste chat."""
    if settings.provider == "anthropic_api":
        return AnthropicProvider(settings)
    if settings.provider == "gemini_api":
        return GeminiProvider(settings)
    if settings.provider == "claude_code":
        return ClaudeCodeProvider(settings)
    return None


def choice_provider(settings: AssistantSettings) -> JevProvider | GeminiProvider:
    """What sits in Jev's slot: Jev, or Gemini as a stand-in while testing."""
    if settings.jev_stand_in == "gemini":
        return GeminiProvider(settings)
    return JevProvider(settings)


def ai_status_report(settings: AssistantSettings) -> dict:
    """Which AI is configured, which versions, whether a key is present. Never the key itself."""
    jev = {**JevProvider(settings).status(), "stand_in": settings.jev_stand_in or None}
    if settings.jev_stand_in:
        stand_in = GeminiProvider(settings)
        g = stand_in.status()
        jev |= {"configured": g["configured"], "key_present": g["key_present"], "base_url": None,
                "model": stand_in.model("choose"), "pinned": is_pinned(stand_in.model("choose")),
                "circuit": g["circuit"], "last_error": g["last_error"]}
    llm = text_provider(settings)
    if llm is not None:
        text = {"provider": settings.provider, **llm.status()}
    elif settings.provider == "claude_chat":
        text = {"provider": "claude_chat", **ClaudeChatProvider().status()}
    else:
        text = {"provider": "off", "configured": False}
    keys = {name: bool(secret(name)) for name in ("TYPESAFE_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY")}
    return {"jev": jev, "llm": text, "keys": keys, "ai_off": not jev["configured"] and not text["configured"]}


def reset_breakers() -> None:
    from tinyml.decide.providers import anthropic_api, claude_code, gemini, jev

    for module in (anthropic_api, claude_code, gemini, jev):
        module.breaker().reset()


__all__ = [
    "AnthropicProvider",
    "ChoicePayload",
    "ChoiceReply",
    "CircuitBreaker",
    "ClaudeChatProvider",
    "ClaudeCodeProvider",
    "GeminiProvider",
    "JevProvider",
    "ProviderUnavailable",
    "TextReply",
    "ai_status_report",
    "build_choice_prompt",
    "choice_provider",
    "build_follow_up_prompt",
    "clean_question",
    "parse_reply",
    "reset_breakers",
    "text_provider",
]
