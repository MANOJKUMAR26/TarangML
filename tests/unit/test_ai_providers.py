"""Jev over HTTP and Claude over the Anthropic API, both faked: keys, pinning, retries, refusals, status."""

import json
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from tinyml.config import AssistantSettings, Settings, load_settings, secret
from tinyml.decide import Decider, Question
from tinyml.decide.providers import (
    AnthropicProvider,
    ChoicePayload,
    JevProvider,
    ProviderUnavailable,
    ai_status_report,
    reset_breakers,
)

ROLES = ["time", "sensor_axis", "label", "recording_id", "ignore"]
JEV = dict(jev_enabled=True, jev_base_url="https://jev.example", jev_model="jev-1.14.0")


def _answer(choice, confidence, model="jev-1.14.0"):
    """A /v1/systemone reply in TypeSafe's documented shape."""
    return {"model": model, "usage": {"input_tokens": 120, "output_tokens": 12},
            "answers": {"decision": {"type": "choice", "choice": choice, "confidence": confidence,
                                     "probabilities": {choice: confidence}}}}


@pytest.fixture(autouse=True)
def no_real_keys(tmp_path, monkeypatch):
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setenv("TINYML_SECRETS", str(tmp_path / "secrets.toml"))
    reset_breakers()
    yield
    reset_breakers()


def _payload() -> ChoicePayload:
    return ChoicePayload("column_role", "What is column c4?", ROLES, {"dtype": "numeric", "unique": 900}, "pump")


def _jev(handler, **overrides) -> JevProvider:
    return JevProvider(AssistantSettings(**{**JEV, **overrides}), transport=httpx.MockTransport(handler))


def test_keys_come_from_env_or_the_secrets_file_never_settings(tmp_path, monkeypatch):
    assert secret("TYPESAFE_API_KEY") is None
    (tmp_path / "secrets.toml").write_text('TYPESAFE_API_KEY = "from-file"\n')
    assert secret("TYPESAFE_API_KEY") == "from-file"
    monkeypatch.setenv("TYPESAFE_API_KEY", "from-env")
    assert secret("TYPESAFE_API_KEY") == "from-env"
    Settings(assistant=AssistantSettings(**JEV)).save()
    assert "from-env" not in Settings.path().read_text()


def test_jev_sends_summaries_with_the_pinned_version_and_returns_its_pick(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=_answer("sensor_axis", 0.93))

    reply = _jev(handler).choose(_payload())
    assert (reply.choice, reply.confidence, reply.version) == ("sensor_axis", 0.93, "jev jev-1.14.0")
    assert str(seen[0].url) == "https://jev.example/v1/systemone"
    body = json.loads(seen[0].content)
    question = body["questions"]["decision"]
    assert body["model"] == "jev-1.14.0" and question["type"] == "choice"
    assert list(question["criteria"]) == ROLES and question["instructions"] == "What is column c4?"
    assert body["state"]["facts"]["unique"] == 900 and body["state"]["use_case"] == "pump"
    assert seen[0].headers["authorization"] == "Bearer k"


def test_jev_retries_once_then_gives_up_and_counts_a_failure(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    calls = []

    def flaky(request):
        calls.append(1)
        return httpx.Response(503) if len(calls) == 1 else httpx.Response(200, json=_answer("label", 0.8))

    assert _jev(flaky).choose(_payload()).choice == "label" and len(calls) == 2

    calls.clear()
    with pytest.raises(ProviderUnavailable, match="HTTP 503"):
        _jev(lambda r: (calls.append(1), httpx.Response(503))[1]).choose(_payload())
    assert len(calls) == 2
    assert JevProvider(AssistantSettings(**JEV)).status()["last_error"] == "HTTP 503"


def test_jev_answer_outside_the_options_is_no_answer(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    reply = _jev(lambda r: httpx.Response(200, json=_answer("temperature", 0.99))).choose(_payload())
    assert reply.choice is None
    noul = {"model": "jev-1.14.0", "answers": {"decision": {"type": "noul", "noul": 0.9}}, "usage": {}}
    assert _jev(lambda r: httpx.Response(200, json=noul)).choose(_payload()).choice is None


def test_jev_rejected_key_is_named_and_not_retried(monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    calls = []
    with pytest.raises(ProviderUnavailable, match="rejected the API key"):
        _jev(lambda r: (calls.append(1), httpx.Response(401))[1]).choose(_payload())
    assert len(calls) == 1


def test_jev_needs_key_url_and_a_pinned_version(monkeypatch):
    assert not JevProvider(AssistantSettings(**JEV)).configured()  # no key
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    assert JevProvider(AssistantSettings(**JEV)).configured()
    assert not JevProvider(AssistantSettings(**{**JEV, "jev_model": "latest"})).configured()
    assert not JevProvider(AssistantSettings(**{**JEV, "jev_model": "jev-latest"})).configured()
    assert not JevProvider(AssistantSettings(**{**JEV, "jev_model": "jev-preview"})).configured()
    assert not JevProvider(AssistantSettings(**{**JEV, "jev_enabled": False})).configured()


class FakeAnthropic:
    def __init__(self, text: str, stop_reason: str = "end_turn"):
        self.text, self.stop_reason, self.calls = text, stop_reason, []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(stop_reason=self.stop_reason, content=[SimpleNamespace(type="text", text=self.text)])


def test_anthropic_chooser_is_held_to_the_options_by_a_schema():
    fake = FakeAnthropic(json.dumps({"choice": "label", "confidence": 0.9, "follow_up": ""}))
    reply = AnthropicProvider(AssistantSettings(), client=fake).choose(_payload())
    assert (reply.choice, reply.follow_up, reply.version) == ("label", None, "anthropic claude-haiku-5-5")
    sent = fake.calls[0]
    assert sent["output_config"]["format"]["schema"]["properties"]["choice"]["enum"] == ROLES
    assert "tools" not in sent


def test_anthropic_refusal_is_treated_as_unavailable_not_as_an_answer():
    fake = FakeAnthropic("", stop_reason="refusal")
    with pytest.raises(ProviderUnavailable, match="declined"):
        AnthropicProvider(AssistantSettings(), client=fake).write("Ask the user one question.")


def test_anthropic_without_a_key_degrades_to_asking_the_user(store):
    settings = Settings(assistant=AssistantSettings(provider="anthropic_api"))
    ans = Decider(store, None, settings).decide(Question("column_role", "c4", "What is c4?", ROLES), ("label", 0.3))
    assert ans.needs_user and ans.choice == "label"
    assert "ANTHROPIC_API_KEY is not set" in store.decision(ans.decision_id)["provider_version"]


def test_jev_picks_and_anthropic_only_writes_the_follow_up(store, monkeypatch):
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    settings = Settings(assistant=AssistantSettings(provider="anthropic_api", **JEV))
    decider = Decider(store, None, settings)
    decider.jev = _jev(lambda r: httpx.Response(200, json=_answer("label", 0.5)))
    fake = FakeAnthropic("Does column c4 name the state of the pump?")
    decider.llm = AnthropicProvider(settings.assistant, client=fake)
    ans = decider.decide(Question("column_role", "c4", "What is c4?", ROLES, {"unique": 3}), ("ignore", 0.2))
    assert ans.needs_user and ans.source == "jev" and ans.choice == "label"
    assert ans.follow_up == "Does column c4 name the state of the pump?"
    assert "output_config" not in fake.calls[0]  # a question was written, no choice was asked for
    assert store.decision(ans.decision_id)["provider_version"] == "jev jev-1.14.0; anthropic claude-haiku-5-5"


def test_status_and_settings_endpoints_never_leak_keys_and_refuse_floating_versions(monkeypatch):
    from tinyml.api.app import app

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret")
    with TestClient(app) as client:
        assert client.get("/api/ai/status").json()["ai_off"] is True
        assert client.put("/api/settings", json={"jev_model": "latest"}).status_code == 400
        assert client.put("/api/settings", json={"anthropic_models": {"qa": "claude-sonnet-latest"}}).status_code == 400
        assert client.put("/api/settings", json={"jev_base_url": "http://plain"}).status_code == 400
        ok = client.put("/api/settings", json={"provider": "anthropic_api", "anthropic_models": {"qa": "claude-opus-5-5"}})
        assert ok.status_code == 200
        status = client.get("/api/ai/status")
    assert "sk-ant-secret" not in status.text and "sk-ant-secret" not in Settings.path().read_text()
    llm = status.json()["llm"]
    assert llm["key_present"] is True and llm["models"]["qa"] == "claude-opus-5-5" and llm["models"]["follow_up"]
    assert status.json()["ai_off"] is False
    assert ai_status_report(load_settings().assistant)["jev"]["configured"] is False


def _gemini_reply(text: str, finish: str = "STOP") -> dict:
    return {"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": finish}]}


def test_gemini_stands_in_for_jev_and_is_logged_as_gemini_not_jev(store, monkeypatch):
    from tinyml.decide.providers import GeminiProvider

    monkeypatch.setenv("GEMINI_API_KEY", "g")
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=_gemini_reply(json.dumps({"choice": "label", "confidence": 0.9,
                                                                   "follow_up": "null"})))

    settings = Settings(assistant=AssistantSettings(provider="gemini_api", jev_stand_in="gemini"))
    decider = Decider(store, None, settings)
    assert isinstance(decider.jev, GeminiProvider)
    decider.jev = GeminiProvider(settings.assistant, transport=httpx.MockTransport(handler))
    ans = decider.decide(Question("column_role", "c4", "What is c4?", ROLES, {"unique": 3}), ("ignore", 0.2))
    assert (ans.choice, ans.source, ans.follow_up) == ("label", "gemini", None)
    assert seen[0].headers["x-goog-api-key"] == "g" and "gemini-3.1-flash-lite" in str(seen[0].url)
    schema = json.loads(seen[0].content)["generationConfig"]["responseSchema"]
    assert schema["properties"]["choice"]["enum"] == ROLES
    assert store.decision(ans.decision_id)["provider_version"] == "gemini gemini-3.1-flash-lite"


def test_gemini_safety_block_and_http_errors_become_unavailable(monkeypatch):
    from tinyml.decide.providers import GeminiProvider

    monkeypatch.setenv("GEMINI_API_KEY", "g")
    blocked = GeminiProvider(AssistantSettings(), transport=httpx.MockTransport(
        lambda r: httpx.Response(200, json=_gemini_reply("", finish="SAFETY"))))
    with pytest.raises(ProviderUnavailable, match="declined"):
        blocked.write("Ask one question.")
    gone = GeminiProvider(AssistantSettings(), transport=httpx.MockTransport(
        lambda r: httpx.Response(404, json={"error": {"message": "model retired"}})))
    with pytest.raises(ProviderUnavailable, match="HTTP 404: model retired"):
        gone.write("Ask one question.")


def test_status_shows_the_gemini_stand_in_without_the_key(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-secret")
    report = ai_status_report(AssistantSettings(provider="gemini_api", jev_stand_in="gemini"))
    assert report["jev"]["stand_in"] == "gemini" and report["jev"]["configured"] is True
    assert report["llm"]["key_present"] is True and "AIza-secret" not in json.dumps(report)
    assert report["keys"] == {"TYPESAFE_API_KEY": False, "ANTHROPIC_API_KEY": False, "GEMINI_API_KEY": True}
