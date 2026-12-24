#!/usr/bin/env python3
"""Questionnaire engine for the bootstrap skill.

    python3 -I questionnaire.py next --profile project-profile.yaml [--questionnaire Q.yaml] [--defaults D.yaml]

`next` prints one JSON object: the next screen of questions, `{"action": "architect"}`, or `{"done": true}`.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

try:
    import yaml
except ImportError:  # pragma: no cover - exercised by hand
    print("PyYAML is needed: pip install pyyaml (or run with: uv run --with pyyaml python3 -I ...)", file=sys.stderr)
    sys.exit(2)

from conditions import evaluate  # noqa: E402

DEFAULT_QUESTIONNAIRE = HERE / ".." / ".." / ".." / "data" / "questionnaire.yaml"
DEFAULT_DEFAULTS = HERE / ".." / ".." / ".." / "defaults" / "house-defaults.yaml"

MAX_PER_SCREEN = 4
# Facts and limits are asked, never recommended.
NEVER_RECOMMENDED = {"A18", "A19", "A20", "A21", "A22", "B8", "B9", "B12"}
ARCHITECT_IDS = {"A18", "A19", "A20", "A21", "A22"}


def load_questions(path) -> list[dict]:
    """Flat list of questions in file order, each with its `section` id added."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    return [{**q, "section": s["id"]} for s in data.get("sections", []) for q in s.get("questions", [])]


def load_yaml_file(path) -> dict:
    p = Path(path)
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.is_file() else {}


def load_defaults(path) -> dict:
    return load_yaml_file(path)


def _answers(profile: dict) -> dict:
    return (profile or {}).get("answers") or {}


def is_prefill(answer) -> bool:
    return isinstance(answer, dict) and answer.get("source") == "prd" and answer.get("confirmed") is not True


def is_answered(answers: dict, qid: str) -> bool:
    return qid in answers and not is_prefill(answers[qid])


def confirmed_answers(profile: dict) -> dict:
    """Answers that may drive conditions: unconfirmed PRD pre-fills are left out."""
    return {qid: a for qid, a in _answers(profile).items() if not is_prefill(a)}


def due_questions(qs: list[dict], profile: dict) -> list[dict]:
    """Questions still to ask, in file order."""
    answers = confirmed_answers(profile)
    architecture_accepted = evaluate("B10 = Accept", answers)
    house_defaults = evaluate("B11 = Yes", answers)
    due = []
    for q in qs:
        if is_answered(answers, q["id"]):
            continue
        if not evaluate(q.get("ask_if", "always"), answers):
            continue
        if q.get("skip_if_architecture") and architecture_accepted:
            continue
        if q.get("b11_default") and house_defaults:
            continue
        due.append(q)
    return due


def build_question(q: dict, profile: dict, defaults: dict) -> dict:
    answer = _answers(profile).get(q["id"])
    prefill = answer.get("value") if is_prefill(answer) else None
    quote = answer.get("quote") if is_prefill(answer) else None
    recommended = None
    if q["id"] not in (defaults.get("no_default") or []) and q["id"] not in NEVER_RECOMMENDED:
        recommended = q.get("default")
    if prefill is not None:
        recommended = prefill
    return {
        "id": q["id"],
        "question": q["question"],
        "type": q["type"],
        "options": list(q.get("options") or []) if q["type"] != "text" else [],
        "multi": q["type"] == "multi",
        "recommended": recommended,
        "prefill": prefill,
        "quote": quote,
    }


def _kind(q: dict) -> str:
    return "text" if q["type"] == "text" else "choice"


def next_step(qs: list[dict], profile: dict, defaults: dict) -> dict:
    due = due_questions(qs, profile)
    if not due:
        return {"done": True}
    first = due[0]
    answers = confirmed_answers(profile)
    if evaluate("B7 = Yes", answers) and not is_answered(answers, "B10") and (first["section"] == "B" or first["id"] in ARCHITECT_IDS):
        return {"action": "architect"}
    batch = []
    for q in due:
        if q["section"] != first["section"] or _kind(q) != _kind(first) or len(batch) == MAX_PER_SCREEN:
            break
        batch.append(q)
    return {
        "screen": {
            "section": first["section"],
            "kind": _kind(first),
            "questions": [build_question(q, profile, defaults) for q in batch],
        }
    }


def cmd_next(args) -> int:
    profile = load_yaml_file(args.profile)
    step = next_step(load_questions(args.questionnaire), profile, load_defaults(args.defaults))
    print(json.dumps(step, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Buildstrata questionnaire engine")
    sub = parser.add_subparsers(dest="command", required=True)
    nxt = sub.add_parser("next", help="print the next screen of questions as JSON")
    nxt.add_argument("--profile", required=True, help="path to project-profile.yaml (missing = empty profile)")
    nxt.add_argument("--questionnaire", default=str(DEFAULT_QUESTIONNAIRE))
    nxt.add_argument("--defaults", default=str(DEFAULT_DEFAULTS))
    nxt.set_defaults(func=cmd_next)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
