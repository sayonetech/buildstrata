#!/usr/bin/env python3
"""Questionnaire engine for the bootstrap skill.

    python3 -I questionnaire.py next --profile project-profile.yaml [--questionnaire Q.yaml] [--defaults D.yaml]

`next` prints one JSON object: the next screen of questions, `{"action": "architect"}`, or `{"done": true}`. A
question the earlier answers leave one option is a screen of its own, when it is reached, with `only_option` set: the
person confirms that option (saved with `source: implied`) or types Other.
Options carry conditions (`option_if`, ADR 0014): a screen shows only the options that fit the earlier answers.
`check` prints one problem per line (exit 1 if any); `check --ready` adds the approval rules, which also apply
whenever the profile has `status: approved`. `summary` prints the profile grouped by who answered.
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

from conditions import evaluate, referenced_ids  # noqa: E402

DEFAULT_QUESTIONNAIRE = HERE / ".." / ".." / ".." / "data" / "questionnaire.yaml"
DEFAULT_DEFAULTS = HERE / ".." / ".." / ".." / "defaults" / "house-defaults.yaml"

MAX_PER_SCREEN = 4
# R5 (extra questions from the requirements) is answered in `extra_questions`, not in `answers`.
EXTRA_QUESTIONS_ID = "R5"
# Facts and limits are asked, never recommended.
NEVER_RECOMMENDED = {"A18", "A19", "A20", "A21", "A22", "B8", "B9", "B12"}
ARCHITECT_IDS = {"A18", "A19", "A20", "A21", "A22"}
# ADR 0046: accepting the architecture never settles these. The architect's value is a proposal, shown first on the
# question's own screen, until the person picks it (`confirmed: true`) or another (`source: user`).
OWN_QUESTION = ("B2", "F1", "F2", "F3")
# The repo layout depends on which apps there are: asked once these are answered, and again when one changes.
ASKED_WITH = {"B2": ("C1", "E1")}
# An app added after the proposal was accepted has no stack from it: these sections are asked when unanswered.
APP_SECTIONS = ("C", "E")
# Questions removed from data/questionnaire.yaml. Older profiles may still hold them: they are ignored,
# never an error, and never reach generation. M2, M3: the report runs on demand only (ADR 0008).
RETIRED_IDS = frozenset({"M2", "M3"})
# Options renamed in data/questionnaire.yaml: an older profile's answer reads as the new text.
# C2 "Vue / Nuxt" generated Nuxt, so it is "Nuxt" now (ADR 0041).
RENAMED_OPTIONS = {"C2": {"Vue / Nuxt": "Nuxt"}}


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
    answers = (profile or {}).get("answers") or {}
    if not any(qid in answers for qid in RENAMED_OPTIONS):
        return answers
    return {qid: _renamed(qid, a) for qid, a in answers.items()}


def _renamed(qid: str, answer):
    names = RENAMED_OPTIONS.get(qid)
    if not names or not isinstance(answer, dict) or "value" not in answer:
        return answer
    v = answer["value"]
    new = [names.get(x, x) for x in v] if isinstance(v, list) else names.get(v, v)
    return answer if new == v else {**answer, "value": new}


def is_prefill(answer) -> bool:
    return isinstance(answer, dict) and answer.get("source") == "prd" and answer.get("confirmed") is not True


def is_approved(profile: dict) -> bool:
    return (profile or {}).get("status") == "approved"


def is_proposal(profile: dict, qid: str, answer) -> bool:
    """The architect's value for a question that keeps its own screen, not picked by the person yet (ADR 0046).
    A profile approved before that rule keeps its answers: the tech lead approved them."""
    return (
        qid in OWN_QUESTION
        and not is_approved(profile)
        and isinstance(answer, dict)
        and answer.get("source") == "architect"
        and answer.get("confirmed") is not True
    )


def apps_now(qid: str, answers: dict) -> dict:
    """The answers `qid` depends on (`ASKED_WITH`), as its `asked_with` records them."""
    found = {ref: answers.get(ref) for ref in ASKED_WITH.get(qid, ())}
    return {ref: a.get("value") if isinstance(a, dict) else None for ref, a in found.items()}


def apps_changed(qid: str, answer: dict, answers: dict) -> bool:
    """Whether an app was added or removed since `qid` was answered. An answer that does not say for which apps it was
    given (an older draft) counts as changed: it is asked once more, with its value first."""
    return qid in ASKED_WITH and answer.get("asked_with") != apps_now(qid, answers)


def is_answered(answers: dict, qid: str) -> bool:
    return qid in answers and not is_prefill(answers[qid])


def confirmed_answers(profile: dict) -> dict:
    """Answers that may drive conditions: unconfirmed PRD pre-fills and proposals (ADR 0046) are left out, and so are
    the architect's answers once B7 is "No" (changed at the summary: those questions are asked again)."""
    answers = {
        qid: a for qid, a in _answers(profile).items() if qid not in RETIRED_IDS and not is_prefill(a) and not is_proposal(profile, qid, a)
    }
    if evaluate("B7 = No", answers):
        answers = {qid: a for qid, a in answers.items() if not (isinstance(a, dict) and a.get("source") == "architect")}
    return answers


def is_answered_r5(profile: dict) -> bool:
    """R5's answers live in `extra_questions`, not in `answers`; a non-empty list means R5 is done."""
    extra = (profile or {}).get("extra_questions")
    return isinstance(extra, list) and bool(extra)


def pending(qid: str, answers: dict, by_id: dict, seen: frozenset = frozenset()) -> bool:
    """Whether `qid` is unanswered and may still be asked: its ask_if holds, or names a question that is pending."""
    q = by_id.get(qid)
    if q is None or qid in answers or qid in seen:
        return False
    expr = q.get("ask_if", "always")
    if evaluate(expr, answers):
        return True
    return any(pending(r, answers, by_id, seen | {qid}) for r in referenced_ids(expr))


def offered_options(q: dict, answers: dict, by_id: dict) -> list[str]:
    """The options that fit the earlier answers (ADR 0014). An option with an `option_if` is offered when its
    condition holds, or while a question it names is still pending (nothing to rule it out yet). When nothing fits
    (an earlier answer was `Other`), every option is offered: the filter never leaves only `Other`."""
    options = list(q.get("options") or [])
    conds = q.get("option_if") or {}
    if not conds:
        return options
    out = []
    for o in options:
        c = conds.get(o)
        if c is None or evaluate(c, answers) or any(pending(r, answers, by_id) for r in referenced_ids(c) if r != q["id"]):
            out.append(o)
    return out or options


def only_option(q: dict, answers: dict, by_id: dict):
    """The one option a single-choice question has left once every question its conditions name is answered, or None."""
    conds = q.get("option_if") or {}
    if q.get("type") != "single" or not conds:
        return None
    if any(pending(r, answers, by_id) for c in conds.values() for r in referenced_ids(c)):
        return None
    offered = offered_options(q, answers, by_id)
    return offered[0] if len(offered) == 1 and len(q.get("options") or []) > 1 else None


def answer_fits(q: dict, answer, answers: dict, by_id: dict) -> bool:
    """Whether a stored answer still fits the earlier answers: each value is `Other` or an offered option, and an
    `implied` answer is still the only option left."""
    if not isinstance(answer, dict) or not q.get("options"):
        return True
    if answer.get("source") == "implied":
        return only_option(q, answers, by_id) == answer.get("value")
    value = answer.get("value")
    offered = offered_options(q, answers, by_id)
    return all(v == "Other" or v in offered for v in (value if isinstance(value, list) else [value]))


def due_questions(qs: list[dict], profile: dict, defaults: dict) -> list[dict]:
    """Questions still to ask, in file order. B11 = Yes never covers `no_default` ids (they stay due). An answer that
    no longer fits the earlier answers (one of them changed) is asked again."""
    answers = confirmed_answers(profile)
    by_id = {q["id"]: q for q in qs}
    no_default = set(defaults.get("no_default") or [])
    architecture_accepted = evaluate("B10 = Accept", answers)
    house_defaults = evaluate("B11 = Yes", answers)
    due = []
    for q in qs:
        if q["id"] == EXTRA_QUESTIONS_ID and is_answered_r5(profile):
            continue
        if is_answered(answers, q["id"]):
            others = {k: v for k, v in answers.items() if k != q["id"]}
            if not is_approved(profile) and apps_changed(q["id"], answers[q["id"]], answers):
                if not any(pending(ref, answers, by_id) for ref in ASKED_WITH[q["id"]]):  # else once those are answered
                    due.append(q)
                continue
            if answer_fits(q, answers[q["id"]], others, by_id) or not evaluate(q.get("ask_if", "always"), others):
                continue
            due.append(q)  # asked again: changed earlier answers rule it out
            continue
        if not evaluate(q.get("ask_if", "always"), answers):
            continue
        if any(pending(ref, answers, by_id) for ref in ASKED_WITH.get(q["id"], ())):
            continue
        if q.get("skip_if_architecture") and architecture_accepted and (is_approved(profile) or q["section"] not in APP_SECTIONS):
            continue
        if q.get("b11_default") and house_defaults and q["id"] not in no_default:
            continue
        due.append(q)
    return due


def recommended_for(q: dict, defaults: dict, offered: list[str] | None = None, answers: dict | None = None):
    """The design recommendation as exact option text, or None.

    Single: a house `suggestions` entry whose `when` holds for `answers` (C4 per C2, ADR 0042), else the
    questionnaire default, only when it is one of the options. Multi: the house `b11` list for the id,
    only when every entry is an option. Never for facts, limits or `no_default` ids; never a PRD pre-fill.
    """
    if q["id"] in (defaults.get("no_default") or []) or q["id"] in NEVER_RECOMMENDED:
        return None
    options = list(q.get("options") or []) if offered is None else offered
    if q["type"] == "multi":
        house = (defaults.get("b11") or {}).get(q["id"])
        if isinstance(house, list) and house:
            return list(house) if all(v in options for v in house) else None
        return default_options(q, options)
    # no answers yet: no suggestion can hold, so the question falls back to its default below
    for s in (defaults.get("suggestions") or []) if answers else []:
        value = s.get(q["id"])
        if isinstance(value, str) and value in options and evaluate(s.get("when", "never"), answers):
            return value
    default = q.get("default")
    return default if default in options else None


def default_options(q: dict, options: list[str]):
    """A multi-choice default written as one line of its options ("Mailpit (email), SeaweedFS S3 (file storage)")
    as the list of those options, in option order; None when the line is not made only of options (#95)."""
    default = q.get("default")
    if not isinstance(default, str) or not default.strip():
        return None
    picked = [o for o in options if o != "Other" and o in default]
    rest = default
    for o in sorted(picked, key=len, reverse=True):
        rest = rest.replace(o, "", 1)
    return picked if picked and not rest.replace(",", "").strip() else None


def build_question(q: dict, profile: dict, defaults: dict, by_id: dict | None = None) -> dict:
    answer = _answers(profile).get(q["id"])
    prefill = answer.get("value") if is_prefill(answer) else None
    quote = answer.get("quote") if is_prefill(answer) else None
    answers = {k: v for k, v in confirmed_answers(profile).items() if k != q["id"]}
    offered = offered_options(q, answers, by_id or {q["id"]: q})
    recommended = recommended_for(q, defaults, offered, answers)
    fits = q["type"] == "text" or all(v == "Other" or v in offered for v in (prefill if isinstance(prefill, list) else [prefill]))
    proposed = answer.get("value") if is_proposal(profile, q["id"], answer) and answer.get("value") in [*offered, "Other"] else None
    if proposed is not None:
        quote = answer.get("quote")
    current = None  # answered before, for other apps: shown first when it is asked again
    if isinstance(answer, dict) and prefill is None and proposed is None and apps_changed(q["id"], answer, answers):
        current = answer.get("value")
    if prefill is not None and not fits:
        prefill, quote = None, None  # a pre-fill that does not fit the earlier answers is not offered
    return {
        "id": q["id"],
        "question": q["question"],
        "type": q["type"],
        "options": offered if q["type"] != "text" else [],
        "multi": q["type"] == "multi",
        "recommended": recommended,
        "prefill": prefill,
        "proposed": proposed,  # the accepted architecture's value; `recommended` (the house default) goes beside it
        "current": current,
        "quote": quote,
        "asked_with": apps_now(q["id"], answers) or None,  # saved with the answer, so a later change asks it again
        "note": q.get("note"),  # shown with the question (#113)
    }


def _kind(q: dict) -> str:
    return "text" if q["type"] == "text" else "choice"


def next_step(qs: list[dict], profile: dict, defaults: dict) -> dict:
    due = due_questions(qs, profile, defaults)
    if not due:
        return {"done": True}
    answers = confirmed_answers(profile)
    if evaluate("B10 = Accept", answers):
        due = [q for q in due if q["id"] in OWN_QUESTION] or due  # right after Accept, never mixed with other questions
    first = due[0]
    by_id = {q["id"]: q for q in qs}
    if evaluate("B7 = Yes", answers) and not is_answered(answers, "B10") and (first["section"] == "B" or first["id"] in ARCHITECT_IDS):
        return {"action": "architect"}
    batch, only = [], None
    for q in due:
        if q["section"] != first["section"] or _kind(q) != _kind(first) or len(batch) == MAX_PER_SCREEN:
            break
        named = {r for c in (q.get("option_if") or {}).values() for r in referenced_ids(c)}
        if batch and named & {b["id"] for b in batch}:
            break  # its options depend on an answer on this screen: it goes on the next one, filtered
        lone = only_option(q, {k: v for k, v in answers.items() if k != q["id"]}, by_id)
        if lone is not None:  # one option left (ADR 0014): a confirmation screen of its own, when it is reached
            if not batch:
                batch, only = [q], lone
            break
        batch.append(q)
    screen = {
        "section": first["section"],
        "kind": _kind(first),
        "questions": [build_question(q, profile, defaults, by_id) for q in batch],
    }
    if only is not None:
        screen["only_option"] = only
    return {"screen": screen}


def non_text_values(profile: dict) -> list[str]:
    """Answers whose value is not text, e.g. an unquoted Yes/No that YAML 1.1 read as true/false."""
    problems = []
    for qid, a in _answers(profile).items():
        value = a.get("value") if isinstance(a, dict) else a
        for v in value if isinstance(value, list) else [value]:
            if v is not None and not isinstance(v, str):
                problems.append(f'{qid}: value {v!r} is not text; write the option text in quotes, e.g. value: "Yes"')
    return problems


def cmd_next(args) -> int:
    profile = load_yaml_file(args.profile)
    problems = non_text_values(profile)
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 1
    step = next_step(load_questions(args.questionnaire), profile, load_defaults(args.defaults))
    print(json.dumps(step, ensure_ascii=False))
    return 0


SOURCES = ("user", "prd", "architect", "default", "implied")
STATUSES = ("draft", "approved")
ALWAYS_ASKED = ("I5", "H8")


def _check_value(q: dict, answer: dict, answers: dict | None = None, by_id: dict | None = None) -> list[str]:
    """Problems with one answer's value. With `answers`, an option that does not fit the other answers is one too."""
    qid, value = q["id"], answer.get("value")
    kind = q["type"]
    options = list(q.get("options") or [])
    if kind == "multi":
        if not isinstance(value, list) or not value:
            return [f"{qid}: a multi-choice answer must be a non-empty list"]
        values = value
    else:
        if not isinstance(value, str) or not value.strip():
            return [f"{qid}: the answer must be a non-empty string"]
        values = [value]
    if not options:
        return [f"{qid}: every text value must be a non-empty string"] if not all(isinstance(v, str) and v.strip() for v in values) else []
    problems = []
    for v in values:
        if v == "Other":
            if not str(answer.get("other") or "").strip():
                problems.append(f"{qid}: 'Other' needs the typed text in `other`")
        elif v not in options:
            problems.append(f"{qid}: {v!r} is not an option; allowed: " + " | ".join(options))
    if problems or answers is None or is_prefill(answer):
        return problems
    others = {k: a for k, a in answers.items() if k != qid}
    if not evaluate(q.get("ask_if", "always"), others):
        return problems  # not asked with these answers: a left-over answer, which the option filter does not judge
    if answer.get("source") == "implied":
        only = only_option(q, others, by_id or {qid: q})
        if only != value:
            problems.append(f"{qid}: source `implied` needs the only option the earlier answers leave; ask it again")
        return problems
    offered = offered_options(q, others, by_id or {qid: q})
    for v in values:
        if v != "Other" and v not in offered:
            problems.append(f"{qid}: {v!r} does not fit the earlier answers; offered: " + " | ".join(offered))
    return problems


def ready_problems(qs: list[dict], profile: dict, defaults: dict) -> list[str]:
    """What stops approval: unconfirmed PRD pre-fills and questions still due."""
    problems = [f"{qid}: PRD pre-fill not confirmed" for qid, a in _answers(profile).items() if is_prefill(a)]
    problems += [f"{q['id']}: still to ask" for q in due_questions(qs, profile, defaults)]
    return problems


def unasked_defaults(qs: list[dict], profile: dict, defaults: dict) -> dict:
    """{id: default} of each never-asked question that applies to this project and is not in the profile yet."""
    answers, confirmed = _answers(profile), confirmed_answers(profile)
    unasked = defaults.get("unasked") or {}
    out = {}
    for q in qs:
        if q.get("ask_if") != "never" or q["id"] in answers or q["id"] in RETIRED_IDS:
            continue
        if q.get("applies_if") and not evaluate(q["applies_if"], confirmed):
            continue
        value = unasked.get(q["id"]) or q.get("default")
        if value:
            out[q["id"]] = value
    return out


def check_profile(qs: list[dict], profile: dict, defaults: dict, ready: bool = False) -> list[str]:
    """Problems with a profile, one message each; empty when valid.

    `ready` (or `status: approved`) adds the approval rules: no unconfirmed pre-fill, nothing still due.
    """
    by_id = {q["id"]: q for q in qs}
    no_default_ids = set(defaults.get("no_default") or [])
    no_default = no_default_ids | set(ALWAYS_ASKED)
    problems = []
    confirmed = confirmed_answers(profile)
    for qid, answer in _answers(profile).items():
        q = by_id.get(qid)
        if q is None and qid in RETIRED_IDS:
            continue
        if q is None:
            problems.append(f"{qid}: not a question in the questionnaire")
            continue
        if not isinstance(answer, dict):
            problems.append(f"{qid}: the answer must be a mapping with `value` and `source`")
            continue
        source = answer.get("source")
        if source not in SOURCES:
            problems.append(f"{qid}: source {source!r} must be one of " + " | ".join(SOURCES))
        elif source == "default" and qid in no_default:
            problems.append(f"{qid}: source `default` is not allowed here; this question is always asked")
        problems.extend(_check_value(q, answer, confirmed, by_id))
    status = (profile or {}).get("status")
    if status is not None and status not in STATUSES:
        problems.append(f"status: {status!r} must be one of " + " | ".join(STATUSES))
    if status == "approved":
        for key in ("approved_by", "approved_at"):
            if not (profile or {}).get(key):
                problems.append(f"{key}: required when status is approved")
    answers = confirmed_answers(profile)
    if evaluate("B11 = Yes", answers):
        for q in qs:
            if (
                q.get("b11_default")
                and q["id"] not in ALWAYS_ASKED
                and q["id"] not in no_default_ids
                and evaluate(q.get("ask_if", "always"), answers)
                and q["id"] not in answers
            ):
                problems.append(f"{q['id']}: B11 is Yes, so this house-default question needs an answer (source: default)")
    if ready or status == "approved":
        problems.extend(ready_problems(qs, profile, defaults))
    return problems


# The clouds deploy.py generates a deploy workflow for (its CLOUDS; a test keeps the two equal)
DEPLOY_CLOUDS = ("AWS", "GCP", "Azure")
IMAGE_PER_APP = "Dockerfile per app + docker-compose for the full stack"


def approval_warnings(confirmed: dict) -> list[str]:
    """What the person should know before approving, that no question says (#152 point 4)."""
    value = lambda qid: str((confirmed.get(qid) or {}).get("value") or "")  # noqa: E731
    f2, f11, n1 = value("F2"), value("F11"), value("N1")
    if not f2.startswith(DEPLOY_CLOUDS):
        return []
    # deploy.py deploys only a web app or an API (a mobile app ships through the stores): with neither, nothing is
    # missing (#176).
    if value("C1") == "No" and not value("B4"):
        return []
    if n1 and not n1.startswith("GitHub Actions"):
        return [
            f"No deploy workflow: N1 ({n1}) is not GitHub Actions, and Buildstrata generates deploy workflows for"
            f" GitHub Actions only, so nothing deploys the apps to {f2}. Write that pipeline by hand, or change N1."
        ]
    if f11 and not f11.startswith("Dockerfile per app"):
        return [
            f"No deploy workflow: F11 ({f11}) builds no image of the apps, so nothing deploys them to {f2}."
            f' "{IMAGE_PER_APP}" gives one; change F11 to get it.'
        ]
    return []


def summary(qs: list[dict], profile: dict, defaults: dict, workspace=None) -> dict:
    """The profile grouped by who answered, plus what is never asked, what is still due and the repos.

    Each repo gets `abs_path`: the workspace (the profile's folder) joined with its `path`, so the person sees
    where the files will land before approving."""
    answers = _answers(profile)
    by_id = {q["id"]: q for q in qs}
    out = {"you": [], "prd": [], "architect": [], "default": [], "implied": [], "not_asked": [], "unanswered_due": [], "repos": []}
    out["warnings"] = approval_warnings(confirmed_answers(profile))
    group = {"user": "you", "prd": "prd", "architect": "architect", "default": "default", "implied": "implied"}

    def entry(qid, value):
        return {"id": qid, "question": by_id[qid]["question"], "value": value}

    listed = set()
    confirmed = confirmed_answers(profile)
    for q in qs:
        answer = answers.get(q["id"])
        if answer and q.get("applies_if") and not evaluate(q["applies_if"], confirmed):
            continue  # #103: a never-asked default an older run wrote for a kind of project this is not
        if isinstance(answer, dict) and answer.get("source") in group:
            out[group[answer["source"]]].append(entry(q["id"], shown_value(answer)))
            listed.add(q["id"])
    unasked = defaults.get("unasked") or {}
    for q in qs:
        if q.get("ask_if") != "never" or q["id"] in listed:
            continue  # already shown with who answered it (#95)
        if q.get("applies_if") and not evaluate(q["applies_if"], confirmed):
            continue  # a default for a kind of project this is not (P12 Shopify on a standalone app)
        answer = answers.get(q["id"])
        value = shown_value(answer) if isinstance(answer, dict) else None
        if value is None:
            value = q.get("default") or unasked.get(q["id"])
        out["not_asked"].append(entry(q["id"], value))
    out["unanswered_due"] = [q["id"] for q in due_questions(qs, profile, defaults)]
    for repo in (profile or {}).get("repos") or []:
        if isinstance(repo, dict):
            path = str(repo.get("path") or repo.get("name") or "")
            abs_path = str(Path(workspace) / path) if workspace is not None else path
            out["repos"].append({k: repo.get(k) for k in ("name", "kind", "stack", "path")} | {"abs_path": abs_path})
    return out


def shown_value(answer: dict):
    """An answer as the person reads it: `Other` as its typed text, and the typed detail kept in `other` after any
    other choice (I3's linter, F1's region)."""
    value = answer.get("value")
    other = str(answer.get("other") or "").strip()
    if not other or value is None:
        return value
    values = value if isinstance(value, list) else [value]
    if "Other" in values:
        shown = [f"Other: {other}" if v == "Other" else v for v in values]
    else:
        shown = [*values[:-1], f"{values[-1]} ({other})"]
    return shown if isinstance(value, list) else shown[0]


SUMMARY_HEADINGS = (
    ("you", "You"),
    ("prd", "From the PRD"),
    ("architect", "From the architect"),
    ("default", "House defaults"),
    ("implied", "Only option left by earlier answers"),
    ("not_asked", "Defaults, not asked"),
)


def format_summary(data: dict) -> str:
    lines = []
    for key, heading in SUMMARY_HEADINGS:
        lines.append(f"{heading}:")
        for e in data.get(key, []):
            value = e["value"]
            value = "(none)" if value is None else ", ".join(map(str, value)) if isinstance(value, list) else value
            lines.append(f"  {e['id']} {e['question']}: {value}")
        if not data.get(key):
            lines.append("  (none)")
    lines.append("Repos (where the files will land):")
    for r in data.get("repos") or []:
        about = ", ".join(str(r[k]) for k in ("kind", "stack") if r.get(k))
        lines.append(f"  {r['name']}{f' ({about})' if about else ''}: {r['abs_path']}")
    if not data.get("repos"):
        lines.append("  (none yet)")
    if data["unanswered_due"]:
        lines.append("Still to ask: " + ", ".join(data["unanswered_due"]))
    if data.get("warnings"):
        lines += ["Before you approve:"] + [f"  {w}" for w in data["warnings"]]
    return "\n".join(lines)


def cmd_check(args) -> int:
    qs, profile, defaults = load_questions(args.questionnaire), load_yaml_file(args.profile), load_defaults(args.defaults)
    problems = check_profile(qs, profile, defaults, ready=args.ready)
    if args.ready:
        # #106: a never-asked default left out passed `check --ready`, and only `summary` showed it. SKILL.md Step 6
        # writes each one (references/profile.md); generation itself accepts a profile without them.
        problems += [
            f"{qid}: never asked, so its default must be in the profile (source: default)"
            for qid in unasked_defaults(qs, profile, defaults)
        ]
    for p in problems:
        print(p)
    return 1 if problems else 0


def cmd_summary(args) -> int:
    workspace = Path(args.profile).resolve().parent
    data = summary(load_questions(args.questionnaire), load_yaml_file(args.profile), load_defaults(args.defaults), workspace)
    print(json.dumps(data, ensure_ascii=False) if args.json else format_summary(data))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Buildstrata questionnaire engine")
    sub = parser.add_subparsers(dest="command", required=True)
    nxt = sub.add_parser("next", help="print the next screen of questions as JSON")
    nxt.add_argument("--profile", required=True, help="path to project-profile.yaml (missing = empty profile)")
    nxt.add_argument("--questionnaire", default=str(DEFAULT_QUESTIONNAIRE))
    nxt.add_argument("--defaults", default=str(DEFAULT_DEFAULTS))
    nxt.set_defaults(func=cmd_next)
    for name, func, help_ in (
        ("check", cmd_check, "print problems with a profile, one per line; exit 1 if any"),
        ("summary", cmd_summary, "print the profile grouped by who answered"),
    ):
        sp = sub.add_parser(name, help=help_)
        sp.add_argument("--profile", required=True, help="path to project-profile.yaml (missing = empty profile)")
        sp.add_argument("--questionnaire", default=str(DEFAULT_QUESTIONNAIRE))
        sp.add_argument("--defaults", default=str(DEFAULT_DEFAULTS))
        if name == "check":
            sp.add_argument("--ready", action="store_true", help="also apply the approval rules (no pre-fill left, nothing due)")
        if name == "summary":
            sp.add_argument("--json", action="store_true", help="print JSON instead of a readable list")
        sp.set_defaults(func=func)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
