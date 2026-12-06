"""Assistant work outside decide(): reading a reply typed in the user's own words, explaining a data
problem, the numbers that show how often people overrule the assistant, and replaying past corrections
to score a provider before its version is changed.

Every task works with the assistant off. Every call is logged in ai_calls without its prompt or answer.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Any

from tinyml.config import Settings, load_settings
from tinyml.decide.core import Decider, Question
from tinyml.decide.guards import unverified_numbers
from tinyml.decide.providers import ChoicePayload, ProviderUnavailable, text_provider
from tinyml.store.db import Store

AUTOMATIC = {"rules", "default", "learned_rule"}
USER = {"user", "user_reply"}


def text_writer(settings: Settings):
    """The LLM that writes text, or None when the assistant is off or is copy-and-paste chat."""
    return text_provider(settings.assistant)


def log_call(store: Store, project_id: str | None, kind: str, provider: str, model: str | None,
             ok: bool, error: str | None = None, latency_ms: int | None = None) -> None:
    store.log_ai_call({"project_id": project_id, "kind": kind, "provider": provider, "model": model,
                       "ok": int(ok), "error": (error or "")[:300] or None, "latency_ms": latency_ms})


# ------------------------------------------------------------------------------------- reply
def interpret_reply(store: Store, decision: dict[str, Any], text: str, settings: Settings | None = None) -> dict[str, Any]:
    """Turn the user's own words into one of the decision's options. Keyword rules first, then the
    chooser (Jev, its stand-in, or the LLM when allowed). Returns choice None when nothing is sure enough."""
    from tinyml.intake.parse import read_reply

    settings = settings or load_settings()
    options = decision["options"]
    decider = Decider(store, decision["project_id"], settings)
    cutoff = decider.cutoff(decision["decision_type"])
    choice, confidence = read_reply(decision["decision_type"], text, options)
    if choice and confidence >= cutoff:
        return {"choice": choice, "confidence": confidence, "source": "rules"}

    chooser = None
    if decider.jev.available():
        chooser = decider.jev
    elif decider.llm is not None and settings.assistant.llm_as_chooser and hasattr(decider.llm, "choose"):
        chooser = decider.llm
    if chooser is None:
        return {"choice": None, "confidence": confidence, "source": "rules", "options": options,
                "message": "Could not tell which option that means. Pick one of the options."}

    asked = decision.get("follow_up") or decision["question"]
    payload = ChoicePayload(
        decision["decision_type"],
        f"The user was asked: {asked} They replied in their own words. Which option does the reply mean?",
        options,
        {**(decision.get("summary") or {}), "user_reply": text.strip()[:500]},
        decision.get("use_case") or "",
    )
    try:
        reply = chooser.choose(payload)
    except ProviderUnavailable as exc:
        log_call(store, decision["project_id"], "reply", chooser.name, None, False, str(exc))
        return {"choice": None, "confidence": 0.0, "source": chooser.name, "options": options,
                "message": "The assistant could not be reached. Pick one of the options."}
    log_call(store, decision["project_id"], "reply", chooser.name, reply.version, True, None, reply.latency_ms)
    if reply.choice and reply.confidence >= decider.choice_bar(decision["decision_type"], chooser.name):
        return {"choice": reply.choice, "confidence": reply.confidence, "source": chooser.name,
                "version": reply.version}
    return {"choice": None, "confidence": reply.confidence, "source": chooser.name, "options": options,
            "guess": reply.choice, "message": "Not sure which option that means. Pick one of the options."}


# ------------------------------------------------------------------------------------- explain
def _explain_prompt(issue: dict[str, Any], spec: dict[str, Any]) -> str:
    return "\n".join([
        "A no-code TinyML tool found a problem in the user's sensor recordings. Explain it to the user.",
        "The user is a hardware engineer, not an ML expert: no ML terms (window, feature, quantization, model).",
        f"What the device should do: {spec.get('description') or '(not given)'}",
        f"Problem code: {issue['code']}",
        f"Severity: {issue['severity']} (fix = the tool already fixed it, warn = worth knowing, block = cannot continue)",
        f"Message the tool showed: {issue['message']}",
        f"Columns involved: {', '.join(issue.get('columns') or []) or '(none)'}",
        "Facts the tool computed:",
        json.dumps(issue.get("detail") or {}, indent=2, default=str, sort_keys=True),
        "Write two or three short sentences: what this means for the device, and what to do next. "
        "Do not include any numbers that are not in the message or facts above.",
    ])


def explain_issue(store: Store, project_id: str, issue: dict[str, Any], spec: dict[str, Any],
                  settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or load_settings()
    base = {"code": issue["code"], "severity": issue["severity"], "message": issue["message"]}
    prompt = _explain_prompt(issue, spec)
    provider = settings.assistant.provider
    if provider == "claude_chat":
        return {**base, "explanation": None, "source": "claude_chat", "prompt": prompt}
    writer = text_writer(settings)
    if writer is None:
        return {**base, "explanation": None, "source": "off",
                "message_only": "The assistant is off, so the message above is the whole explanation."}

    version = writer.version("explain") if provider != "claude_code" else writer.version()
    key = "explain:" + hashlib.sha256(json.dumps([prompt, version]).encode()).hexdigest()
    cached = store.cached_step(key)
    if cached:
        return {**base, **cached, "cached": True}
    try:
        reply = writer.write(prompt, task="explain", max_tokens=300)
    except ProviderUnavailable as exc:
        log_call(store, project_id, "explain", writer.name, version, False, str(exc))
        return {**base, "explanation": None, "source": "unavailable", "error": str(exc)}
    log_call(store, project_id, "explain", writer.name, reply.version, True, None, reply.latency_ms)
    out = {"explanation": reply.text, "source": writer.name, "version": reply.version,
           "unverified_numbers": unverified_numbers(reply.text, [prompt])}
    store.cache_step(key, "explain", out)
    return {**base, **out, "cached": False}


# ------------------------------------------------------------------------------------- stats
def _empty() -> dict[str, Any]:
    return {"total": 0, "settled_automatically": 0, "settled_by_assistant": 0, "user_confirmed": 0,
            "user_overrode": 0, "pending": 0, "assistant_overridden": 0, "_assistant_resolved": 0, "_lat": []}


def _finish(bucket: dict[str, Any]) -> dict[str, Any]:
    resolved = bucket["total"] - bucket["pending"]
    lat = bucket.pop("_lat")
    assistant_resolved = bucket.pop("_assistant_resolved")
    return {
        **bucket,
        "override_rate": round(bucket["user_overrode"] / resolved, 3) if resolved else None,
        "assistant_override_rate": round(bucket["assistant_overridden"] / assistant_resolved, 3)
        if assistant_resolved else None,
        "assistant_latency_ms_avg": round(sum(lat) / len(lat)) if lat else None,
    }


def decision_stats(store: Store, project_id: str | None = None) -> dict[str, Any]:
    """How decisions were settled and how often people overruled what was picked: by decision type,
    by who picked, and by month. Plus counts, failures and latency of the other assistant calls."""
    groups: dict[str, dict[str, dict[str, Any]]] = {"by_type": defaultdict(_empty), "by_source": defaultdict(_empty),
                                                    "by_month": defaultdict(_empty)}
    overall = _empty()
    for row in store.decisions(project_id, limit=1_000_000):
        keys = {"by_type": row["decision_type"], "by_source": row["source"], "by_month": row["created_at"][:7]}
        from_assistant = row["source"] not in AUTOMATIC | USER
        for bucket in [overall, *(groups[g][k] for g, k in keys.items())]:
            bucket["total"] += 1
            if row["final_choice"] is None:
                bucket["pending"] += 1
            elif row["final_source"] in USER:
                bucket["user_confirmed" if row["final_choice"] == row["answer"] else "user_overrode"] += 1
            elif row["final_source"] in AUTOMATIC:
                bucket["settled_automatically"] += 1
            else:
                bucket["settled_by_assistant"] += 1
            if from_assistant and row["final_choice"] is not None:
                bucket["_assistant_resolved"] += 1
                if row["final_choice"] != row["answer"]:
                    bucket["assistant_overridden"] += 1
            if from_assistant and row.get("latency_ms"):
                bucket["_lat"].append(row["latency_ms"])

    calls: dict[str, dict[str, Any]] = defaultdict(lambda: {"calls": 0, "failed": 0, "_lat": []})
    for call in store.ai_calls(project_id, limit=1_000_000):
        bucket = calls[f"{call['kind']}:{call['provider']}"]
        bucket["calls"] += 1
        bucket["failed"] += 0 if call["ok"] else 1
        if call["latency_ms"]:
            bucket["_lat"].append(call["latency_ms"])
    ai_calls = {}
    for key, bucket in sorted(calls.items()):
        lat = bucket.pop("_lat")
        ai_calls[key] = {**bucket, "latency_ms_avg": round(sum(lat) / len(lat)) if lat else None}

    return {
        "overall": _finish(overall),
        **{name: {k: _finish(v) for k, v in sorted(g.items())} for name, g in groups.items()},
        "ai_calls": ai_calls,
    }


# ------------------------------------------------------------------------------------- eval
def evaluate(store: Store, target: str, decision_type: str | None = None, limit: int = 50,
             settings: Settings | None = None) -> dict[str, Any]:
    """Replay decisions people settled themselves through a chooser and score its picks against theirs.
    Examples from the same project are held out so a past answer cannot leak into its own test."""
    settings = settings or load_settings()
    decider = Decider(store, None, settings)
    if target == "jev":
        chooser = decider.jev
        if not chooser.available():
            raise ProviderUnavailable("Jev (or its stand-in) is not configured or is paused")
    elif target == "llm":
        chooser = decider.llm
        if chooser is None or not hasattr(chooser, "choose") or not chooser.available():
            raise ProviderUnavailable("No LLM that can pick an option is configured")
    else:
        raise ValueError("target must be 'jev' or 'llm'")

    types = [decision_type] if decision_type else [
        r["decision_type"] for r in store.all("SELECT DISTINCT decision_type FROM decisions WHERE final_source = 'user'")
    ]
    per_type: dict[str, dict[str, Any]] = {}
    version = None
    budget = max(1, min(limit, 200))
    for kind in types:
        if budget <= 0:
            break
        rows = store.corrected_examples(kind, limit=budget)
        budget -= len(rows)
        bar = decider.choice_bar(kind, chooser.name)
        stats = {"cases": 0, "answered": 0, "correct": 0, "unavailable": 0, "above_bar": 0, "correct_above_bar": 0}
        for row in rows:
            q = Question(kind, row["decision_key"], row["question"], row["options"], row["summary"] or {},
                         row.get("use_case") or "", row.get("fingerprint"))
            examples = [ex for ex in decider._similar_examples(q, limit=10)
                        if ex["id"] != row["id"] and (row["project_id"] is None or ex["project_id"] != row["project_id"])][:3]
            payload = ChoicePayload(kind, q.text, q.options, q.summary, q.use_case, examples)
            stats["cases"] += 1
            try:
                reply = chooser.choose(payload)
            except ProviderUnavailable as exc:
                stats["unavailable"] += 1
                log_call(store, row["project_id"], "eval", chooser.name, None, False, str(exc))
                continue
            log_call(store, row["project_id"], "eval", chooser.name, reply.version, True, None, reply.latency_ms)
            version = reply.version
            if reply.choice is None:
                continue
            stats["answered"] += 1
            hit = reply.choice == row["final_choice"]
            stats["correct"] += hit
            if reply.confidence >= bar:
                stats["above_bar"] += 1
                stats["correct_above_bar"] += hit
        stats["accuracy"] = round(stats["correct"] / stats["cases"], 3) if stats["cases"] else None
        stats["precision_above_bar"] = (round(stats["correct_above_bar"] / stats["above_bar"], 3)
                                        if stats["above_bar"] else None)
        stats["bar"] = bar
        per_type[kind] = stats
    return {"target": target, "provider": chooser.name, "version": version, "by_type": per_type}


__all__ = ["decision_stats", "evaluate", "explain_issue", "interpret_reply", "log_call",
           "text_writer"]
