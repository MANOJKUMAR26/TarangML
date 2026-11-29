"""Who decides what: learned rules only for data decisions, Jev picks, the LLM only asks, severity only rises."""

import json
import os
import sqlite3
import stat

from tinyml.config import AssistantSettings, Settings
from tinyml.data.prepare import _Issues
from tinyml.decide import Answer, Decider, Question
from tinyml.decide.providers import ChoiceReply, CircuitBreaker, clean_question
from tinyml.store import Store

ROLES = ["time", "sensor_axis", "label", "recording_id", "ignore"]


def _fake_claude(tmp_path, monkeypatch, result: str) -> None:
    fake = tmp_path / "claude"
    reply = json.dumps({"result": result}).replace("'", "'\\''")
    fake.write_text(f"#!/bin/sh\nif [ \"$1\" = --version ]; then echo 9.9; exit 0; fi\necho '{reply}'\n")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")


class FakeJev:
    name = "jev"

    def __init__(self, choice: str, confidence: float):
        self.reply = ChoiceReply(choice, confidence, "jev-test-1.0", latency_ms=12)
        self.payloads = []

    def available(self) -> bool:
        return True

    def choose(self, payload):
        self.payloads.append(payload)
        return self.reply


def test_corrections_to_sentence_decisions_never_become_rules(store):
    decider = Decider(store, None, Settings())
    q = Question("connectivity", "pump_health", "How will it talk?", ["wifi", "ble", "cellular", "none", "any"],
                 {"mentioned": None}, "alert me when the pump looks odd")
    for _ in range(4):
        ans = decider.decide(q, ("any", 0.5))
        decider.record_user_choice(ans.decision_id, "wifi")
    assert store.learned_rules() == []
    later = Question("connectivity", "pump_health", "How will it talk?", q.options, {"mentioned": "ble"},
                     "pump alarm over bluetooth to a phone")
    assert decider.decide(later, ("ble", 0.9)).choice == "ble"


def test_learned_column_rule_matches_on_fingerprint_not_just_name(store):
    decider = Decider(store, None, Settings())
    label_like = Question("column_role", "state", "What is column 'state'?", ROLES, {}, "",
                          fingerprint="state|text|u2-12|noinc")
    for _ in range(3):
        ans = decider.decide(label_like, ("ignore", 0.4))
        decider.record_user_choice(ans.decision_id, "label")
    assert decider.decide(label_like, ("ignore", 0.4)).source == "learned_rule"
    numeric = Question("column_role", "state", "What is column 'state'?", ROLES, {}, "",
                       fingerprint="state|numeric|u50+|noinc")
    assert decider.decide(numeric, ("sensor_axis", 0.9)).source == "rules"


def test_text_decisions_find_examples_by_the_users_words(store):
    decider = Decider(store, None, Settings())
    opts = ["battery", "plugged"]
    ans = decider.decide(Question("power", "pump_health", "Battery?", opts, {}, "solar panel pump sensor"),
                         ("battery", 0.5))
    decider.record_user_choice(ans.decision_id, "plugged")
    examples = decider._similar_examples(Question("power", "x", "Battery?", opts, {}, "a solar pump"))
    assert [e["final_choice"] for e in examples] == ["plugged"]
    assert decider._similar_examples(Question("power", "x", "Battery?", opts, {}, "wrist band")) == []


def test_jev_decides_when_confident_and_gets_the_full_question(store):
    decider = Decider(store, "p1", Settings())
    decider.jev = FakeJev("sensor_axis", 0.92)
    q = Question("column_role", "c4", "What is column c4?", ROLES, {"min": 0, "max": 1}, "pump vibration")
    ans = decider.decide(q, ("label", 0.4))
    assert ans.choice == "sensor_axis" and ans.source == "jev" and not ans.needs_user
    sent = decider.jev.payloads[0]
    assert sent.question == q.text and sent.summary == q.summary and sent.use_case == "pump vibration"
    row = store.decision(ans.decision_id)
    assert row["provider_version"] == "jev-test-1.0" and row["latency_ms"] == 12


def test_with_jev_present_the_llm_only_writes_the_follow_up(store, tmp_path, monkeypatch):
    _fake_claude(tmp_path, monkeypatch, "Does column c4 hold readings from the sensor?")
    decider = Decider(store, None, Settings(assistant=AssistantSettings(provider="claude_code")))
    decider.jev = FakeJev("label", 0.5)
    ans = decider.decide(Question("column_role", "c4", "What is column c4?", ROLES, {}), ("ignore", 0.3))
    assert ans.needs_user and ans.choice == "label" and ans.source == "jev"
    assert ans.follow_up == "Does column c4 hold readings from the sensor?"


def test_llm_choice_must_clear_a_higher_bar_than_the_cutoff(store, tmp_path, monkeypatch):
    _fake_claude(tmp_path, monkeypatch, json.dumps({"choice": "ignore", "confidence": 0.8, "follow_up": None}))
    settings = Settings(assistant=AssistantSettings(provider="claude_code"))  # column_role cut-off 0.75
    ans = Decider(store, None, settings).decide(
        Question("column_role", "c4", "What is column c4?", ROLES, {}), ("label", 0.4))
    assert ans.needs_user and ans.choice == "ignore" and ans.source == "claude_code"


def test_assistant_can_raise_but_never_lower_a_data_problem():
    class Says:
        def __init__(self, choice):
            self.choice = choice

        def decide(self, q, guess):
            return Answer(self.choice, 0.99, "jev")

    lowered = _Issues(Says("fix"))  # type: ignore[arg-type]
    lowered.add("no_sensor_columns", "No sensor columns were found.")
    assert lowered.items[0].severity == "block"
    raised = _Issues(Says("block"))  # type: ignore[arg-type]
    raised.add("gaps", "Found 2 gaps.")
    assert raised.items[0].severity == "block"


def test_circuit_breaker_opens_after_repeated_failures():
    breaker = CircuitBreaker(threshold=2, cooldown_s=60)
    breaker.failure()
    assert breaker.allow()
    breaker.failure()
    assert not breaker.allow() and breaker.state == "open"
    breaker.cooldown_s = 0
    assert breaker.allow()


def test_follow_up_text_is_one_question_or_nothing():
    assert clean_question('"Is it plugged in or on a battery?" Thanks!') == "Is it plugged in or on a battery?"
    assert clean_question("I think it is battery.") is None


def test_old_workspace_gets_new_decision_columns(tmp_path):
    path = tmp_path / "old.db"
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT, "
                 "decision_type TEXT NOT NULL, decision_key TEXT NOT NULL, question TEXT NOT NULL, "
                 "summary TEXT NOT NULL, options TEXT NOT NULL, answer TEXT, confidence REAL, source TEXT NOT NULL, "
                 "provider_version TEXT, follow_up TEXT, final_choice TEXT, final_source TEXT, build_passed INTEGER, "
                 "created_at TEXT NOT NULL, updated_at TEXT NOT NULL)")
    conn.close()
    store = Store(path)
    cols = {r["name"] for r in store.all("PRAGMA table_info(decisions)")}
    assert {"latency_ms", "fingerprint", "use_case"} <= cols
