#!/usr/bin/env python3
"""The deterministic half of buildstrata:estimate (ADR 0012): check the estimate, add up the hours, warn.

Files, in `<repo>/docs/estimation/`: `estimate.yaml` (the baseline Claude wrote from the team's sheet),
`actuals/<date>-<slug>.yaml` (one per logged piece of work, never edited) and `changes.md` (not read here).

  estimate.py check                                  is estimate.yaml valid, and do its phases add up to its total?
  estimate.py status [--json]                        every phase: estimate, used, left, status; with the sibling repos
  estimate.py plan-check --phase phase-2 --hours 90 [--plan PATH]
                                                     do these hours fit what is left of the phase, after the plans
                                                     written but not yet logged? exit 3 if not
  estimate.py log --phase phase-2 --hours 100 --work "Reschedule and cancel" [--plan PATH] [--by NAME] [--date YYYY-MM-DD]
                  [--corrects FILE]                  write one new actuals file, then show the phase and the M5 warning.
                                                     --corrects names an earlier entry this one replaces in the totals
  estimate.py roadmap                                the phases table for ROADMAP.md

`--dir` is the repo (or the workspace, before the repos exist); the default is the current folder. Sibling repos come
from the `repos` list of `project-profile.yaml` in that folder: a repo sits at `<workspace>/<path>`. The M5 limit is
that profile's M5 answer, else the house default. In a git worktree, the siblings are found from the main checkout,
while this worktree's own actuals are counted. Written plans are `docs/superpowers/plans/*.md` with a line
`Estimate: <hours> h (phase <id>)`; a plan named by an actuals entry's `plan` is logged, so it is not counted twice,
and one that says `Estimate: dropped (<why>)` is not counted.
Exit 0: done; 1: a problem the output names (a check that failed, a missing file, an unknown phase); 2: bad arguments
or PyYAML missing; 3: the plan does not fit.
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # the same rule as bootstrap: say how to install it, then stop
    print("PyYAML is needed: pip install pyyaml (or run with: uv run --with pyyaml python3 -I ...)", file=sys.stderr)
    sys.exit(2)

PLUGIN = Path(__file__).resolve().parents[3]
ESTIMATION = Path("docs/estimation")
PHASE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
PLANS = Path("docs/superpowers/plans")
PLAN_ESTIMATE = re.compile(r"^\s*Estimate:\s*(\d+(?:\.\d+)?)\s*h\s*\(phase\s+([A-Za-z0-9][A-Za-z0-9_-]*)\)", re.M)
DOES_NOT_FIT = 3


class Problem(Exception):
    """A problem the person has to see; the message says what to do."""


# ---- reading ----------------------------------------------------------------------------------------------


def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0


def check_estimate(data) -> list[str]:
    """Everything wrong with an estimate.yaml mapping; [] when it is valid."""
    if not isinstance(data, dict):
        return ["estimate.yaml: must be a mapping"]
    out = []
    if data.get("version") != 1:
        out.append("version: must be 1")
    if data.get("unit") != "hours":
        out.append("unit: must be hours (the estimate is in hours)")
    if not (isinstance(data.get("source"), str) and data["source"].strip()):
        out.append("source: the path of the sheet this was read from")
    if not _number(data.get("total")):
        out.append("total: the sheet's own total, a number of hours above 0")
    phases = data.get("phases")
    if not (isinstance(phases, list) and phases):
        return out + ["phases: a list of at least one phase"]
    seen = set()
    for i, p in enumerate(phases):
        where = f"phases[{i}]"
        if not isinstance(p, dict):
            out.append(f"{where}: must be a mapping")
            continue
        pid = p.get("id")
        if not (isinstance(pid, str) and PHASE_ID.fullmatch(pid)):
            out.append(f"{where}.id: a short id such as phase-1")
        elif pid in seen:
            out.append(f"{where}.id: {pid} is used twice")
        seen.add(pid)
        if not (isinstance(p.get("name"), str) and p["name"].strip()):
            out.append(f"{where}.name: the phase's name, as the sheet gives it")
        if not _number(p.get("hours")):
            out.append(f"{where}.hours: a number of hours above 0")
        features = p.get("features", [])
        if not (isinstance(features, list) and all(isinstance(f, str) and f.strip() for f in features)):
            out.append(f"{where}.features: a list of names")
        if "milestone" in p and not isinstance(p["milestone"], str):
            out.append(f"{where}.milestone: text, as the sheet gives it")
    if not out:
        added = sum(p["hours"] for p in phases)
        if abs(added - data["total"]) > 1e-9:
            out.append(
                f"total: the sheet says {_h(data['total'])} but its phases add up to {_h(added)}. "
                "Ask the estimate's owner which is right; do not change either number yourself"
            )
    return out


def load_estimate(repo: Path) -> dict:
    path = repo / ESTIMATION / "estimate.yaml"
    if not path.is_file():
        raise Problem(f"{path}: not found. At setup, buildstrata:estimate writes it from the team's estimate sheet")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise Problem(f"{path}: not valid YAML: {e}") from e
    if problems := check_estimate(data):
        raise Problem(f"{path}:\n" + "\n".join(f"  - {p}" for p in problems))
    return data


def check_actual(data) -> list[str]:
    if not isinstance(data, dict):
        return ["must be a mapping"]
    out = []
    date = data.get("date")
    if isinstance(date, datetime.date):
        date = date.isoformat()
    if not (isinstance(date, str) and DATE.fullmatch(date)):
        out.append("date: YYYY-MM-DD")
    if not (isinstance(data.get("phase"), str) and data["phase"]):
        out.append("phase: the phase id from estimate.yaml")
    if not _number(data.get("hours")):
        out.append("hours: a number above 0")
    if not (isinstance(data.get("work"), str) and data["work"].strip()):
        out.append("work: what the hours were for")
    if "corrects" in data and not (isinstance(data["corrects"], str) and data["corrects"].strip()):
        out.append("corrects: the file name of the entry this one replaces")
    return out


def load_actuals(repo: Path) -> tuple[list[dict], list[str]]:
    """(valid entries, problems) from one repo's actuals folder."""
    folder = repo / ESTIMATION / "actuals"
    entries, problems = [], []
    for path in sorted(folder.glob("*.yaml")) if folder.is_dir() else []:
        rel = path.relative_to(repo).as_posix()
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            problems.append(f"{repo.name}/{rel}: not valid YAML, not counted")
            continue
        if bad := check_actual(data):
            problems.append(f"{repo.name}/{rel}: {'; '.join(bad)}; not counted")
            continue
        entries.append({**data, "file": rel})
    # a correcting entry replaces the one it names in the totals; neither file is ever edited
    corrected = {Path(e["corrects"]).name for e in entries if e.get("corrects")}
    for e in entries:
        if Path(e["file"]).name in corrected:
            e["replaced"] = True
    return [e for e in entries if not e.get("replaced")], problems


def plan_key(repo: Path, value: str) -> str:
    """One spelling for a plan path: relative to the repo when it is inside it (`./x`, absolute, from a worktree)."""
    path = Path(value)
    full = (path if path.is_absolute() else repo / path).resolve()
    try:
        return full.relative_to(repo.resolve()).as_posix()
    except ValueError:
        # outside this repo, for example the same plan in the main checkout: compare from docs/ on
        parts = full.parts
        return "/".join(parts[parts.index("docs") :]) if "docs" in parts else full.as_posix()


def logged_plans(repo: Path, entries: list[dict]) -> set[str]:
    return {plan_key(repo, e["plan"]) for e in entries if isinstance(e.get("plan"), str)}


def open_plans(repo: Path, logged: set[str], leave_out: str | None) -> list[tuple[str, str, float]]:
    """(plan path, phase, hours) for each written plan whose hours are not logged yet.

    A plan that will not be built says `Estimate: dropped (<why>)` instead of its hours, and is not counted."""
    folder = repo / PLANS
    out = []
    mine = plan_key(repo, leave_out) if leave_out else None
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        rel = path.relative_to(repo).as_posix()
        if rel in logged or rel == mine:
            continue
        found = PLAN_ESTIMATE.search(path.read_text(encoding="utf-8", errors="replace"))
        if found:
            out.append((rel, found.group(2), float(found.group(1))))
    return out


# ---- the project around a repo -----------------------------------------------------------------------------


def m5_limit(answer) -> int | None:
    """The overrun limit in percent from M5's option text; None for no warning."""
    if not isinstance(answer, str) or "no warning" in answer.lower():
        return None
    found = re.search(r"(\d+)\s*%", answer)
    return int(found.group(1)) if found else None


def house_m5() -> str | None:
    """M5's default, for a repo with no profile: the questionnaire's, since M5 is asked (not in `unasked`, #95)."""
    path = PLUGIN / "data" / "questionnaire.yaml"
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError):
        return None
    for section in data.get("sections") or [] if isinstance(data, dict) else []:
        for q in section.get("questions") or []:
            if q.get("id") == "M5" and isinstance(q.get("default"), str):
                return q["default"]
    return None


def main_checkout(repo: Path) -> Path:
    """The main checkout of a git worktree; the repo itself otherwise."""
    try:
        common = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            env={k: v for k, v in os.environ.items() if not k.startswith("GIT_")},  # not a hook's GIT_DIR
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return repo
    common_dir = Path(common)
    return common_dir.parent.resolve() if common and common_dir.name == ".git" else repo


def project(repo: Path) -> dict:
    """This repo, the sibling repos on disk and the ones missing, and the M5 answer, from project-profile.yaml."""
    repo = repo.resolve()
    anchor = main_checkout(repo)  # where the repo sits among its siblings
    info = {"repos": [(repo.name, repo)], "missing": [], "m5": house_m5(), "note": None}
    path = repo / "project-profile.yaml"
    try:
        profile = yaml.safe_load(path.read_text(encoding="utf-8")) if path.is_file() else None
    except yaml.YAMLError:
        profile = None
    if not isinstance(profile, dict):
        info["note"] = "no project-profile.yaml here, so only this repo is counted"
        return info
    m5 = (profile.get("answers") or {}).get("M5")
    if isinstance(m5, dict) and isinstance(m5.get("value"), str):
        info["m5"] = m5["value"]
    paths = [r["path"] for r in profile.get("repos") or [] if isinstance(r, dict) and isinstance(r.get("path"), str)]
    mine = next((p for p in paths if anchor.parts[-len(Path(p).parts) :] == Path(p).parts), None)
    workspace = anchor.parents[len(Path(mine).parts) - 1] if mine else repo  # before generation: the workspace itself
    info["repos"] = [(repo.name, repo)] if mine else []
    for p in paths:
        if p == mine:
            continue
        where = (workspace / p).resolve()
        if where == repo:
            continue
        if (where / ESTIMATION).is_dir():
            info["repos"].append((p, where))
        else:
            info["missing"].append(p)
    if not info["repos"]:
        info["repos"] = [(repo.name, repo)]
    return info


# ---- the numbers --------------------------------------------------------------------------------------------


def _h(n) -> str:
    return f"{n:g} h"


def tally(repo: Path) -> dict:
    estimate = load_estimate(repo)
    info = project(repo)
    limit = m5_limit(info["m5"])
    used: dict[str, float] = {p["id"]: 0 for p in estimate["phases"]}
    problems, unknown, differs, logged = [], [], [], set()
    mine = yaml.safe_dump(estimate, sort_keys=True)
    for name, where in info["repos"]:
        entries, bad = load_actuals(where)
        problems += bad
        if where == repo.resolve():
            logged = logged_plans(repo, entries)
        for e in entries:
            if e["phase"] in used:
                used[e["phase"]] += e["hours"]
            else:
                unknown.append(f"{name}/{e['file']}: phase {e['phase']} is not in estimate.yaml ({_h(e['hours'])})")
        other = where / ESTIMATION / "estimate.yaml"
        if where != repo.resolve() and other.is_file():
            try:
                if yaml.safe_dump(yaml.safe_load(other.read_text(encoding="utf-8")), sort_keys=True) != mine:
                    differs.append(name)
            except yaml.YAMLError:
                differs.append(name)
    phases = []
    for p in estimate["phases"]:
        u = used[p["id"]]
        over = (u - p["hours"]) / p["hours"] * 100
        if u == 0:
            status = "not started"
        elif u <= p["hours"]:
            status = "within"
        elif limit is not None and over > limit:
            status = "over limit"
        else:
            status = "over"
        phases.append({**p, "used": u, "left": p["hours"] - u, "over_percent": round(max(over, 0), 1), "status": status})
    return {
        "estimate": estimate,
        "phases": phases,
        "total": estimate["total"],
        "used": sum(used.values()),
        "limit": limit,
        "m5": info["m5"],
        "counted": [n for n, _ in info["repos"]],
        "missing": info["missing"],
        "note": info["note"],
        "differs": differs,
        "unknown": unknown,
        "problems": problems,
        "logged_plans": logged,
    }


def phase_of(t: dict, pid: str) -> dict:
    found = next((p for p in t["phases"] if p["id"] == pid), None)
    if not found:
        raise Problem(f"phase {pid} is not in estimate.yaml (phases: {', '.join(p['id'] for p in t['phases'])})")
    return found


def phase_line(p: dict, limit) -> str:
    line = f"{p['id']} {p['name']}: {_h(p['used'])} of {_h(p['hours'])}"
    if p["status"] == "over limit":
        return (
            f"{line}, {p['over_percent']:g}% over (the limit is {limit}%). Tell the PM: {p.get('milestone') or 'its milestone'} is at risk"
        )
    if p["status"] == "over":
        return f"{line}, {p['over_percent']:g}% over" + (f" (under the {limit}% limit)" if limit is not None else "")
    return f"{line}, {_h(p['left'])} left"


def footer(t: dict) -> list[str]:
    out = []
    counted = f"Counted from: {', '.join(t['counted'])}."
    if t["missing"]:
        counted += f" Not checked out here: {', '.join(t['missing'])}, so their hours are missing."
    out.append(counted)
    if t["note"]:
        out.append(f"Note: {t['note']}.")
    if t["differs"]:
        out.append(f"⚠️ estimate.yaml differs in: {', '.join(t['differs'])}. After a revised estimate, every repo needs the same file.")
    out += [f"⚠️ {u}" for u in t["unknown"]]
    out += [f"⚠️ {p}" for p in t["problems"]]
    return out


# ---- commands ------------------------------------------------------------------------------------------------


def cmd_check(args) -> int:
    path = args.dir / ESTIMATION / "estimate.yaml"
    if not path.is_file():
        print(f"{path}: not found", file=sys.stderr)
        return 1
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        print(f"{path}: not valid YAML: {e}", file=sys.stderr)
        return 1
    problems = check_estimate(data)
    if not problems and not (args.dir / data["source"]).is_file():
        problems.append(f"source: {data['source']} is not in this folder; keep the sheet next to estimate.yaml")
    for p in problems:
        print(f"{path}: {p}", file=sys.stderr)
    if problems:
        return 1
    print(f"{path}: ok, {len(data['phases'])} phases, {_h(data['total'])}")
    return 0


def cmd_status(args) -> int:
    t = tally(args.dir)
    if args.json:
        t = {k: v for k, v in t.items() if k not in ("estimate", "logged_plans")}
        print(json.dumps(t, indent=2, default=str))
        return 0
    pct = t["used"] / t["total"] * 100
    print(f"{_h(t['used'])} of {_h(t['total'])} used ({pct:.0f}%).\n")
    print("| Phase | Estimate | Used | Left | Status |\n|---|---:|---:|---:|---|")
    marks = {"over limit": "🔴 ", "over": "🟠 "}
    for p in t["phases"]:
        status = p["status"] + (f", {p['over_percent']:g}%" if p["status"].startswith("over") else "")
        print(f"| {p['id']} {p['name']} | {_h(p['hours'])} | {_h(p['used'])} | {_h(p['left'])} | {marks.get(p['status'], '')}{status} |")
    print()
    for p in t["phases"]:
        if p["status"] == "over limit":
            print("🔴 " + phase_line(p, t["limit"]))
    print("\n".join(footer(t)))
    return 0


def _hours(value: float, what: str) -> None:
    if not (math.isfinite(value) and value > 0):
        raise Problem(f"--hours: {what}, a number above 0")


def cmd_plan_check(args) -> int:
    _hours(args.hours, "the plan's hours")
    t = tally(args.dir)
    p = phase_of(t, args.phase)
    pending = [o for o in open_plans(args.dir, t["logged_plans"], args.plan) if o[1] == p["id"]]
    booked = sum(h for _, _, h in pending)
    free = p["left"] - booked
    fits = args.hours <= free
    left = _h(max(free, 0)) + " left" + ("" if free >= 0 else f" (already {_h(-free)} over)")
    used = f"{_h(p['used'])} of {_h(p['hours'])} used"
    if pending:
        used += ", " + ", ".join(f"{_h(h)} in {path}" for path, _, h in pending) + " planned and not logged yet"
    if fits:
        print(f"Fits: the plan needs {_h(args.hours)}; {p['id']} {p['name']} has {left} ({used}).")
    else:
        print(
            f"Does not fit: the plan needs {_h(args.hours)}, but {p['id']} {p['name']} has {left} ({used}). "
            "Cut the plan to fit, or ask the estimate's owner for more hours first."
        )
        if pending:
            print(
                "A plan listed above that will not be built, or whose hours were logged without --plan: "
                "replace its Estimate line with `Estimate: dropped (<why>)`, or log with --plan, and it no longer counts."
            )
    if t["missing"]:
        print(f"This answer leaves out {', '.join(t['missing'])}: their hours are not counted, so the phase may have less left.")
    print("\n".join(footer(t)))
    return 0 if fits else DOES_NOT_FIT


def slug(text: str) -> str:
    return "-".join(re.findall(r"[a-z0-9]+", text.lower()))[:50].strip("-") or "work"


def cmd_log(args) -> int:
    _hours(args.hours, "the hours the person stated")
    if not args.work.strip():
        raise Problem("--work: what the hours were for")
    date = args.date or datetime.date.today().isoformat()
    if not DATE.fullmatch(date):
        raise Problem("--date: YYYY-MM-DD")
    phase_of(tally(args.dir), args.phase)  # the phase must exist before anything is written
    if args.corrects:
        old = args.dir / ESTIMATION / "actuals" / Path(args.corrects).name
        if not old.is_file():
            raise Problem(f"--corrects: {old} not found; give the file name of the entry to replace")
        try:
            replaced = yaml.safe_load(old.read_text(encoding="utf-8"))
        except yaml.YAMLError:
            replaced = None
        if not args.plan and isinstance(replaced, dict) and isinstance(replaced.get("plan"), str):
            args.plan = replaced["plan"]  # the plan stays logged through the correction
    entry = {"date": date, "phase": args.phase, "hours": args.hours, "work": args.work.strip()}
    if args.corrects:
        entry["corrects"] = Path(args.corrects).name
    if args.plan:
        entry["plan"] = args.plan
    if args.by:
        entry["by"] = args.by
    folder = args.dir / ESTIMATION / "actuals"
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{date}-{slug(args.work)}"
    for n in range(1, 1000):
        path = folder / (f"{base}.yaml" if n == 1 else f"{base}-{n}.yaml")
        try:
            with path.open("x", encoding="utf-8") as f:  # never overwrite an entry
                yaml.safe_dump(entry, f, sort_keys=False, allow_unicode=True)
            break
        except FileExistsError:
            continue
    else:
        raise Problem(f"{folder}: no free file name for {base}")
    t = tally(args.dir)
    p = phase_of(t, args.phase)
    print(f"Logged {_h(args.hours)} on {p['id']} {p['name']} in {path.relative_to(args.dir).as_posix()}.")
    print(("🔴 " if p["status"] == "over limit" else "") + phase_line(p, t["limit"]) + ".")
    print("\n".join(footer(t)))
    return 0


def cmd_roadmap(args) -> int:
    e = load_estimate(args.dir)
    print("| Phase | Features | Hours | Milestone |\n|---|---|---:|---|")
    for p in e["phases"]:
        print(f"| {p['id']} {p['name']} | {', '.join(p.get('features', []))} | {p['hours']:g} | {p.get('milestone', '')} |")
    delivery = f" Delivery: {e['delivery']}." if e.get("delivery") else ""
    print(f"\nTotal: {_h(e['total'])}.{delivery} Source: `{e['source']}`.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    commands = {}
    for name, fn, helptext in (
        ("check", cmd_check, "validate estimate.yaml"),
        ("status", cmd_status, "every phase against its estimate"),
        ("plan-check", cmd_plan_check, "do a plan's hours fit its phase?"),
        ("log", cmd_log, "write one actuals file"),
        ("roadmap", cmd_roadmap, "the phases table for ROADMAP.md"),
    ):
        p = sub.add_parser(name, help=helptext)
        p.add_argument("--dir", type=Path, default=Path("."), help="the repo, or the workspace before the repos exist")
        commands[name] = (fn, p)
    commands["status"][1].add_argument("--json", action="store_true")
    for name in ("plan-check", "log"):
        commands[name][1].add_argument("--phase", required=True)
        commands[name][1].add_argument("--hours", type=float, required=True)
        commands[name][1].add_argument("--plan")
    commands["log"][1].add_argument("--work", required=True)
    commands["log"][1].add_argument("--corrects")
    commands["log"][1].add_argument("--by")
    commands["log"][1].add_argument("--date")
    args = ap.parse_args(argv)
    try:
        return commands[args.cmd][0](args)
    except Problem as e:
        print(str(e), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
