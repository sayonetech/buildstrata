#!/usr/bin/env python3
"""Check that a plan covers every live acceptance criterion of its spec (ADR 0049).

Usage: plan_check.py <plan.md> [--write-digest | --accept-change]

The plan names its spec in a `**Spec:** <path>` line (Superpowers' writing-plans header); the path is found from the
current folder or from any folder above the plan. Each task is a `### Task N: ...` heading; it names the criteria it
builds in a `**Criteria:** AC-1, AC-3` line and proves them with a step holding a `Run:` line and, after it, an
`Expected:` line that does not expect a failure (the red step of a test-first pair proves nothing alone).
A criterion counts as covered only through a Criteria line: a mention in prose or code does not.

Prints one line of JSON and exits 0 when the plan covers the spec, 1 when it has problems, 2 on bad usage or an
unreadable file (message on stderr):

  {"ok": false, "spec": "docs/superpowers/specs/...", "criteria": ["AC-1", ...],
   "tasks": [{"n": 1, "title": "...", "criteria": ["AC-1"], "verify": true}],
   "uncovered": ["AC-8"], "unknown": [{"task": 4, "criterion": "AC-12"}], "no_verify": ["AC-3"],
   "digest": "0123456789ab", "digest_changed": false, "problems": ["..."]}

The digest is a hash of the live criteria's ids and texts. `--write-digest` records it in the plan as
`<!-- plan-check digest: <hex> -->`, only when the check passes; when the spec's criteria change after that,
`digest_changed` is true and the plan needs a new estimate (buildstrata:estimate, Change). Once the plan is
updated for the change, `--accept-change` treats the change as handled and, when nothing else is wrong, records
the new digest. When the feature has a UI spec beside its spec (`<date>-<topic>-ui-spec.md`, any date), the plan
must name it in a `**UI spec:** <path>` line, so the build reads the screens too. The `**Spec:**` line may be a
path or a Markdown link to it. Standard library only.
"""

import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "spec-template" / "scripts"))
from spec_check import _lines  # noqa: E402
from spec_check import check as spec_check

TASK = re.compile(r"^#{2,4}\s+Task\s+(\d+)\s*[:.)-]?\s*(.*)$", re.IGNORECASE)
# The label only: `**Criteria:**`, `**Criteria**:`, `__Criteria:__` or `Criteria:`, at most 3 spaces in (4 is a code
# block), optionally after a list marker, and followed by an AC id. Prose that starts with the word does not count.
CRITERIA_LINE = re.compile(
    r"^ {0,3}(?:[-*+]\s+)?(?:\*\*Criteria:\*\*|\*\*Criteria\*\*:|__Criteria:__|__Criteria__:|Criteria:)\s*(`?AC-\d+.*)$",
    re.IGNORECASE,
)
AC = re.compile(r"\bAC-(\d+)\b")
# A label, not prose: `Run:`, `**Run:**`, `**Run**:` or `Run` followed by a code span; the same for `Expected`
# (with a colon). "Running ..." or "Expectedly ..." are not verify steps.
RUN = re.compile(r"^[\s>*+-]*(?:\*\*|__)?Run(?::(?:\*\*|__)?|(?:\*\*|__):|\s+`)\s*\S", re.IGNORECASE)
EXPECTED = re.compile(r"^[\s>*+-]*(?:\*\*|__)?Expected(?::(?:\*\*|__)?|(?:\*\*|__):)\s*(\S.*)$", re.IGNORECASE)
SPEC_LINK = re.compile(r"^[\s>*+-]*(?:\*\*|__)?Spec:?(?:\*\*|__)?:?\s*\[[^\]]*\]\(<?([^)>\s]+\.md)>?\)", re.IGNORECASE)
SPEC_LINE = re.compile(r"^[\s>*+-]*(?:\*\*|__)?Spec:?(?:\*\*|__)?:?\s*`?([^`\s]+\.md)`?", re.IGNORECASE)
UI_SPEC_LINE = re.compile(r"^[\s>*+-]*(?:\*\*|__)?UI spec:?(?:\*\*|__)?:?\s*(?:\[[^\]]*\]\()?<?`?([^`)>\s]+\.md)", re.IGNORECASE)
DIGEST = re.compile(r"<!--\s*plan-check digest:\s*([0-9a-f]{12})\s*-->")


def _sort(ids):
    return sorted(set(ids), key=lambda s: int(s.split("-")[1]))


def spec_path(plan_text):
    """The path in the plan's **Spec:** line, or None."""
    for _, line in _lines(plan_text):
        m = SPEC_LINK.match(line) or SPEC_LINE.match(line)
        if m:
            return m.group(1)
    return None


def digest_of(criteria):
    live = sorted((c["id"], " ".join(c["text"].split())) for c in criteria if not c["dropped"])
    return hashlib.sha256(json.dumps(live).encode()).hexdigest()[:12]


def _tasks(plan_text):
    """Tasks in the plan: number, title, criteria named on Criteria lines, and whether a verify step is there: a `Run:`
    line followed by its `Expected:` line, expecting something other than a failure (a red step alone proves
    nothing). Lines in fenced code blocks are ignored; Run and Expected are read from all lines (a command often sits
    in a fence right after `Run:`)."""
    tasks, current = [], None
    outside = {i for i, _ in _lines(plan_text)}
    for i, raw in enumerate(plan_text.replace("\r\n", "\n").split("\n")):
        line = raw.rstrip()
        m = TASK.match(line) if i in outside else None
        if m:
            current = {"n": int(m.group(1)), "title": m.group(2).strip(), "criteria": [], "run": False, "verify": False}
            tasks.append(current)
            continue
        if current is None:
            continue
        if i in outside and re.match(r"^#{1,3}\s", line):  # another section ends the task; #### steps do not
            current = None
            continue
        if i in outside:
            c = CRITERIA_LINE.match(line)
            if c:
                current["criteria"] += [f"AC-{n}" for n in AC.findall(c.group(1))]
                continue
        if RUN.match(line):
            current["run"] = True
        e = EXPECTED.match(line)
        if e:
            if current["run"] and not re.sub(r"[`*_\s]", "", e.group(1)).lower().startswith("fail"):
                current["verify"] = True
            current["run"] = False
    return [{"n": t["n"], "title": t["title"], "criteria": _sort(t["criteria"]), "verify": t["verify"]} for t in tasks]


def check(plan_text, spec_text, spec_name=None, accept_change=False, ui_spec=None):
    """Check a plan's text against its spec's text. Returns the dict described in the module docstring.
    accept_change: the person re-planned for changed criteria, so a changed digest is not a problem.
    ui_spec: the feature's UI spec path when one exists; the plan must name it in a `**UI spec:**` line."""
    problems = []
    spec = spec_check(spec_text)
    if not spec["ok"]:
        problems.append("the spec does not pass spec_check.py: " + "; ".join(spec["problems"]))
    live = _sort(c["id"] for c in spec["criteria"] if not c["dropped"])
    tasks = _tasks(plan_text)
    if not tasks:
        problems.append("no tasks (### Task N: headings)")

    cited = {ac for t in tasks for ac in t["criteria"]}
    uncovered = [ac for ac in live if ac not in cited]
    unknown = [{"task": t["n"], "criterion": ac} for t in tasks for ac in t["criteria"] if ac not in live]
    verified = {ac for t in tasks if t["verify"] for ac in t["criteria"]}
    no_verify = [ac for ac in live if ac in cited and ac not in verified]

    for ac in uncovered:
        problems.append(f"{ac} has no task (add it to a task's Criteria line)")
    for u in unknown:
        problems.append(f"Task {u['task']} cites {u['criterion']}, which is not a live criterion of the spec")
    for ac in no_verify:
        problems.append(f"{ac} has no verify step (a Run: line and an Expected: line in a task that cites it)")

    digest = digest_of(spec["criteria"])
    recorded = DIGEST.search(plan_text)
    changed = bool(recorded) and recorded.group(1) != digest
    if changed and not accept_change:
        problems.append(
            "the spec's criteria changed since this plan was checked: re-plan and get a new estimate (buildstrata:estimate, Change)"
        )
    named = None
    if ui_spec:
        lines = [UI_SPEC_LINE.match(line) for _, line in _lines(plan_text)]
        named = any(m and Path(m.group(1)).name == Path(ui_spec).name for m in lines)
        if not named:
            problems.append(
                f"the feature has a UI spec ({ui_spec}) the plan does not name: add `**UI spec:** {ui_spec}` under the"
                " **Spec:** line, and give each screen a task"
            )
    return {
        "ok": not problems,
        "spec": spec_name,
        "criteria": live,
        "tasks": tasks,
        "uncovered": uncovered,
        "unknown": unknown,
        "no_verify": no_verify,
        "digest": digest,
        "digest_changed": changed,
        "ui_spec": ui_spec,
        "ui_spec_named": named,
        "problems": problems,
    }


def find_spec(rel, plan_path):
    """The spec file: the path as given (absolute or from the current folder), else from a folder above the plan."""
    p = Path(rel)
    if p.is_file():
        return p
    for parent in Path(plan_path).resolve().parents:
        if (parent / rel).is_file():
            return parent / rel
    return None


def find_ui_spec(rel, found):
    """The feature's UI spec beside its spec, matched by topic (the date may differ): `<date>-<topic>-ui-spec.md` for
    `<date>-<topic>-design.md`. Returned in the same form as the spec's path, or None."""
    topic = re.sub(r"-design$", "", re.sub(r"^\d{4}-\d{2}-\d{2}-", "", Path(found).stem))
    hits = sorted(Path(found).parent.glob(f"*{topic}-ui-spec.md"))
    hits = [h for h in hits if re.sub(r"^\d{4}-\d{2}-\d{2}-", "", h.name) == f"{topic}-ui-spec.md"]
    return (Path(rel).parent / hits[-1].name).as_posix() if hits else None


def write_digest(plan_path, plan_text, digest):
    line = f"<!-- plan-check digest: {digest} -->"
    if DIGEST.search(plan_text):
        new = DIGEST.sub(line, plan_text, count=1)
    else:
        lines = plan_text.split("\n")
        at = next((i for i, x in enumerate(lines) if SPEC_LINE.match(x)), 0)
        lines[at + 1 : at + 1] = ["", line]
        new = "\n".join(lines)
    if new != plan_text:
        # Keep the file's own byte-order mark and line endings: the plan was read as text, which drops both.
        raw = Path(plan_path).read_bytes()
        bom = b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b""
        eol = "\r\n" if b"\r\n" in raw else "\n"
        Path(plan_path).write_bytes(bom + new.replace("\r\n", "\n").replace("\n", eol).encode("utf-8"))


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    write = "--write-digest" in args
    accept = "--accept-change" in args
    args = [a for a in args if a not in ("--write-digest", "--accept-change")]
    if len(args) != 1:
        print("usage: plan_check.py <plan.md> [--write-digest | --accept-change]", file=sys.stderr)
        return 2
    try:
        with open(args[0], encoding="utf-8-sig") as f:
            plan_text = f.read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"plan_check.py: cannot read {args[0]}: {e}", file=sys.stderr)
        return 2
    rel = spec_path(plan_text)
    if rel is None:
        result = {"ok": False, "spec": None, "problems": ["no **Spec:** line naming the spec in the plan's header"]}
        print(json.dumps(result))
        return 1
    found = find_spec(rel, args[0])
    if found is None:
        print(json.dumps({"ok": False, "spec": rel, "problems": [f"spec not found: {rel}"]}))
        return 1
    ui = find_ui_spec(rel, found)
    try:
        spec_text = found.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as e:
        print(f"plan_check.py: cannot read {found}: {e}", file=sys.stderr)
        return 2
    result = check(plan_text, spec_text, rel, accept_change=accept, ui_spec=ui)
    if result["ok"] and (accept or (write and not result["digest_changed"])):
        write_digest(args[0], plan_text, result["digest"])
    print(json.dumps(result))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
