"""Checks on what an LLM writes. Every number shown to a user must come from code, so any number in an
LLM answer that does not appear in the text it was given is flagged as unverified."""

from __future__ import annotations

import re

_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")


def _values(text: str) -> set[float]:
    out = set()
    for match in _NUMBER.finditer(text or ""):
        try:
            out.add(round(float(match.group(0).replace(",", "")), 6))
        except ValueError:
            continue
    return out


def unverified_numbers(answer: str, sources: list[str]) -> list[str]:
    """Numbers in `answer` that appear in none of `sources`, in the order they were written."""
    known: set[float] = set()
    for source in sources:
        known |= _values(source)
    flagged: list[str] = []
    for match in _NUMBER.finditer(answer or ""):
        raw = match.group(0)
        try:
            value = round(float(raw.replace(",", "")), 6)
        except ValueError:
            continue
        if value not in known and raw not in flagged:
            flagged.append(raw)
    return flagged
