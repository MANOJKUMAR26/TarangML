"""The AI endpoints: replies in the user's own words, explanations, override statistics, evaluation, and
package questions. Every provider is faked; nothing here makes a network call."""

import pytest
from fastapi.testclient import TestClient

from tinyml.config import AssistantSettings, Settings
from tinyml.decide import Decider, Question, assist
from tinyml.decide.guards import unverified_numbers
from tinyml.decide.providers import ChoiceReply, TextReply, reset_breakers

ROLES = ["time", "sensor_axis", "label", "recording_id", "ignore"]


@pytest.fixture(autouse=True)
def no_real_keys(tmp_path, monkeypatch):
    for name in ("TYPESAFE_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TINYML_SECRETS", str(tmp_path / "secrets.toml"))
    reset_breakers()


class FakeChooser:
    def __init__(self, name: str, choice: str | None, confidence: float):
        self.name = name
        self.reply = ChoiceReply(choice, confidence, f"{name}-test-1", latency_ms=9)
        self.payloads = []

    def available(self) -> bool:
        return True

    def choose(self, payload):
        self.payloads.append(payload)
        return self.reply


class FakeWriter:
    name = "anthropic_api"

    def __init__(self, text: str):
        self.text = text
        self.calls = 0

    def available(self) -> bool:
        return True

    def version(self, task: str = "follow_up") -> str:
        return "anthropic claude-test"

    def write(self, prompt: str, task: str = "follow_up", max_tokens: int = 400) -> TextReply:
        self.calls += 1
        return TextReply(self.text, self.version(task), 21)


def _client():
    from tinyml.api.app import app

    return TestClient(app)


def _decision(client, pid: str, kind: str) -> dict:
    return next(d for d in client.get("/api/decisions", params={"project_id": pid}).json() if d["decision_type"] == kind)


def test_numbers_an_answer_adds_are_flagged_and_known_ones_are_not():
    source = "Longest gap 2.50 s across 1000 rows."
    assert unverified_numbers("The gap of 2.5 s in 1,000 rows is fine.", [source]) == []
    assert unverified_numbers("It needs 7 more minutes, about 7 recordings.", [source]) == ["7"]


def test_one_project_rechecking_three_times_does_not_create_a_rule(store):
    decider_one = Decider(store, "p1", Settings())
    q = Question("column_role", "state", "What is column 'state'?", ROLES, {}, "", fingerprint="state|text|u2|noinc")
    for _ in range(3):
        decider_one.record_user_choice(decider_one.decide(q, ("ignore", 0.4)).decision_id, "label")
    assert store.learned_rule("column_role", "state|text|u2|noinc") is None
    for project in ("p2", "p3"):
        decider = Decider(store, project, Settings())
        decider.record_user_choice(decider.decide(q, ("ignore", 0.4)).decision_id, "label")
    assert store.learned_rule("column_role", "state|text|u2|noinc")["support"] == 3


def test_a_stand_in_in_jevs_slot_must_clear_the_higher_bar(store):
    decider = Decider(store, None, Settings())
    q = Question("column_role", "c4", "What is c4?", ROLES)
    decider.jev = FakeChooser("gemini", "label", 0.8)  # cutoff 0.75, stand-in bar 0.85
    assert decider.decide(q, ("ignore", 0.2)).needs_user
    decider.jev = FakeChooser("jev", "label", 0.8)
    assert decider.decide(q, ("ignore", 0.2)).source == "jev"


def test_picking_an_option_in_the_log_changes_the_project_too():
    with _client() as client:
        pid = client.post("/api/projects", json={"description": "Detect pump faults"}).json()["project"]["id"]
        d = _decision(client, pid, "connectivity")
        res = client.patch(f"/api/decisions/{d['id']}", json={"choice": "cellular"})
        assert res.status_code == 200 and res.json()["final_source"] == "user"
        assert client.get(f"/api/projects/{pid}").json()["project"]["spec"]["connectivity"] == "cellular"
        assert client.patch(f"/api/decisions/{d['id']}", json={"choice": "carrier pigeon"}).status_code == 400


def test_a_column_role_picked_in_the_log_updates_the_dataset():
    with _client() as client:
        pid = client.post("/api/projects", json={"description": "Detect harsh braking and sharp turns in vans"}).json()[
            "project"]["id"]
        client.post(f"/api/projects/{pid}/demo-data", json={"dataset": "driving"})
        d = next(x for x in client.get("/api/decisions", params={"project_id": pid}).json()
                 if x["decision_type"] == "column_role" and x["decision_key"] == "az")
        client.patch(f"/api/decisions/{d['id']}", json={"choice": "ignore"})
        assert client.get(f"/api/projects/{pid}").json()["dataset"]["roles"]["az"] == "ignore"


def test_a_plain_reply_is_read_by_rules_and_applied():
    with _client() as client:
        pid = client.post("/api/projects", json={"description": "Detect pump faults"}).json()["project"]["id"]
        d = _decision(client, pid, "connectivity")
        res = client.post(f"/api/decisions/{d['id']}/reply", json={"text": "It talks to a phone app over Bluetooth"}).json()
        assert res["applied"] and res["choice"] == "ble" and res["source"] == "rules"
        assert res["decision"]["final_source"] == "user_reply"
        assert client.get(f"/api/projects/{pid}").json()["project"]["spec"]["connectivity"] == "ble"


def test_an_unclear_reply_with_the_assistant_off_returns_the_options():
    with _client() as client:
        pid = client.post("/api/projects", json={"description": "Detect pump faults"}).json()["project"]["id"]
        d = _decision(client, pid, "connectivity")
        res = client.post(f"/api/decisions/{d['id']}/reply", json={"text": "not sure yet"}).json()
        assert not res["applied"] and res["choice"] is None and res["options"] == d["options"]
        assert client.post(f"/api/decisions/{d['id']}/reply", json={"text": "  "}).status_code == 400


def test_an_unclear_reply_goes_to_jev_with_the_reply_and_no_raw_rows(store, monkeypatch):
    jev = FakeChooser("jev", "none", 0.9)
    monkeypatch.setattr("tinyml.decide.core.choice_provider", lambda settings: jev)
    decider = Decider(store, "p1", Settings())
    ans = decider.decide(Question("connectivity", "pump", "How will it send alerts?", ["wifi", "ble", "none"],
                                  {"mentioned": None}, "pump monitor"), ("wifi", 0.4))
    reading = assist.interpret_reply(store, store.decision(ans.decision_id), "it just beeps on site", Settings())
    assert reading["choice"] == "none" and reading["source"] == "jev"
    sent = jev.payloads[-1]
    assert sent.summary["user_reply"] == "it just beeps on site" and sent.options == ["wifi", "ble", "none"]
    assert store.ai_calls("p1")[0]["kind"] == "reply"


def test_explain_is_off_without_an_assistant_and_cached_and_checked_with_one(store, monkeypatch):
    issue = {"code": "gaps", "severity": "warn", "message": "Found 3 gap(s) in the recordings (longest 1.20 s).",
             "columns": [], "detail": {"gaps": 3, "longest_s": 1.2}}
    off = assist.explain_issue(store, "p1", issue, {"description": "pump"}, Settings())
    assert off["source"] == "off" and off["explanation"] is None
    writer = FakeWriter("Three gaps, the longest 1.2 s, mean about 40 readings are missing.")
    monkeypatch.setattr(assist, "text_provider", lambda settings: writer)
    on = Settings(assistant=AssistantSettings(provider="anthropic_api"))
    first = assist.explain_issue(store, "p1", issue, {"description": "pump"}, on)
    second = assist.explain_issue(store, "p1", issue, {"description": "pump"}, on)
    assert first["explanation"].startswith("Three gaps") and first["unverified_numbers"] == ["40"]
    assert second["cached"] and writer.calls == 1
    assert [c["kind"] for c in store.ai_calls("p1")] == ["explain"]


def test_explain_endpoint_finds_the_issue_in_the_latest_upload():
    with _client() as client:
        pid = client.post("/api/projects", json={"description": "Detect harsh braking and sharp turns in vans"}).json()[
            "project"]["id"]
        assert client.post(f"/api/projects/{pid}/datasets/issues/gaps/explain").status_code == 400
        issues = client.post(f"/api/projects/{pid}/demo-data", json={"dataset": "driving"}).json()["issues"]
        assert client.post(f"/api/projects/{pid}/datasets/issues/no_such_code/explain").status_code == 404
        if issues:
            res = client.post(f"/api/projects/{pid}/datasets/issues/{issues[0]['code']}/explain").json()
            assert res["source"] == "off" and res["message"] == issues[0]["message"]


def test_stats_count_overrides_by_type_source_and_month(store):
    decider = Decider(store, "p1", Settings())
    decider.jev = FakeChooser("jev", "label", 0.95)
    q = Question("column_role", "c4", "What is c4?", ROLES)
    kept = decider.decide(q, ("ignore", 0.2))
    overruled = decider.decide(q, ("ignore", 0.2))
    decider.record_user_choice(overruled.decision_id, "sensor_axis")
    decider.decide(Question("column_role", "t", "What is t?", ROLES), ("time", 0.99))
    stats = assist.decision_stats(store, "p1")
    jev = stats["by_source"]["jev"]
    assert jev["total"] == 2 and jev["user_overrode"] == 1 and jev["assistant_override_rate"] == 0.5
    assert stats["by_source"]["rules"]["settled_automatically"] == 1
    assert stats["overall"]["total"] == 3 and kept.source == "jev"
    assert list(stats["by_month"]) == [store.decision(kept.decision_id)["created_at"][:7]]


def test_eval_scores_a_chooser_against_what_people_chose_and_holds_out_the_same_project(store, monkeypatch):
    for project, choice in (("p1", "label"), ("p2", "label"), ("p3", "recording_id")):
        decider = Decider(store, project, Settings())
        ans = decider.decide(Question("column_role", "state", "What is state?", ROLES, {}, "", "state|text"),
                             ("ignore", 0.3))
        decider.record_user_choice(ans.decision_id, choice)
    jev = FakeChooser("jev", "label", 0.9)
    monkeypatch.setattr("tinyml.decide.core.choice_provider", lambda settings: jev)
    report = assist.evaluate(store, "jev", "column_role", 10, Settings())
    row = report["by_type"]["column_role"]
    assert row["cases"] == 3 and row["correct"] == 2 and row["accuracy"] == 0.667
    assert row["above_bar"] == 3 and row["precision_above_bar"] == 0.667
    for payload in jev.payloads:
        assert all(ex["final_choice"] for ex in payload.examples)
    assert len(store.ai_calls()) == 3


def test_eval_endpoint_refuses_when_nothing_can_choose():
    with _client() as client:
        assert client.post("/api/decisions/eval", json={"target": "jev"}).status_code == 409
        assert client.post("/api/decisions/eval", json={"target": "oracle"}).status_code == 400
        assert client.post("/api/decisions/eval", json={"target": "jev", "limit": 0}).status_code == 400


def test_ask_uses_the_api_provider_logs_the_call_and_flags_made_up_numbers(monkeypatch):
    import tinyml.api.app as api

    writer = FakeWriter("Use the chip with 777 KB of flash.")
    monkeypatch.setattr(api, "text_provider", lambda settings: writer)
    with _client() as client:
        client.put("/api/settings", json={"provider": "anthropic_api"})
        pid = client.post("/api/projects", json={"description": "Detect pump faults"}).json()["project"]["id"]
        res = client.post(f"/api/projects/{pid}/ask", json={"question": "Which chip?"}).json()
        assert res["answer"].startswith("Use the chip") and res["source"] == "anthropic_api"
        assert res["unverified_numbers"] == ["777"]
        stats = client.get("/api/decisions/stats", params={"project_id": pid}).json()
        assert stats["ai_calls"]["qa:anthropic_api"]["calls"] == 1


def test_swagger_lists_the_ai_endpoints_under_one_tag():
    with _client() as client:
        spec = client.get("/openapi.json").json()
    ai = {path for path, ops in spec["paths"].items() for op in ops.values() if "AI" in op.get("tags", [])}
    assert ai >= {"/api/ai/status", "/api/decisions", "/api/decisions/stats", "/api/decisions/eval",
                  "/api/decisions/{decision_id}", "/api/decisions/{decision_id}/reply",
                  "/api/projects/{project_id}/ask", "/api/projects/{project_id}/datasets/issues/{code}/explain",
                  "/api/learned-rules"}
