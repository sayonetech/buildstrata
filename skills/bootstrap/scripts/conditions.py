"""Condition grammar for questionnaire `ask_if` expressions.

    always | never | clause (( and | or ) clause)*      -- `and` binds tighter than `or`
    clause: QID = v | QID != v | QID includes v | QID set

In templates a clause may also name a stack-pack value, `pack.<name>`; it compares like an answer. The
questionnaire and the agent catalog take question ids only (scripts/check.py).

Matching is case-insensitive. `=` is true when any answer starts with v, `includes` when any answer
contains v, `!=` when the question is answered and any answer does not start with v, `set` when it is
answered. Every clause on an unanswered question is false.
"""

from __future__ import annotations

import re

CLAUSE = re.compile(r"([A-Z]+\d+[a-z]?|pack\.[a-z][a-z0-9_]*)\s*(!=|=|includes|set)(?:\s+(.+?))?")


def parse(expr: str) -> list[list[tuple[str, str, str]]]:
    """OR of ANDs of (qid, op, value). `always` is [[]] (one empty AND), `never` is [] (no alternatives)."""
    text = expr.strip()
    if text == "always":
        return [[]]
    if text == "never":
        return []
    if not text:
        raise ValueError("empty condition")
    out = []
    for alt in text.split(" or "):
        group = []
        for part in alt.split(" and "):
            part = part.strip()
            m = CLAUSE.fullmatch(part)
            if not m or (m.group(2) == "set") != (m.group(3) is None):
                raise ValueError(f"bad condition clause {part!r} in {expr!r}")
            group.append((m.group(1), m.group(2), m.group(3) or ""))
        out.append(group)
    return out


def answer_values(answers: dict, qid: str) -> list[str]:
    """The answer to one question as lower-case strings. `Other` yields "other" plus the typed text; unanswered is []."""
    a = answers.get(qid)
    if isinstance(a, dict):
        a = a.get("value")
        extra = answers[qid].get("other")
        values = a if isinstance(a, list) else [a]
        values = values + ([extra] if extra and any(str(v).strip().lower() == "other" for v in values) else [])
    else:
        values = a if isinstance(a, list) else [a]
    return [str(v).strip().lower() for v in values if v not in (None, "")]


def _clause(qid: str, op: str, want: str, answers: dict) -> bool:
    got = answer_values(answers, qid)
    if not got:
        return False
    want = want.lower()
    if op == "set":
        return True
    if op == "includes":
        return any(want in v for v in got)
    hit = any(v.startswith(want) for v in got)
    return hit if op == "=" else any(not v.startswith(want) for v in got)


def evaluate(expr: str, answers: dict) -> bool:
    return any(all(_clause(q, o, v, answers) for q, o, v in group) for group in parse(expr))


def referenced_ids(expr: str) -> set[str]:
    return {q for group in parse(expr) for q, _, _ in group}
