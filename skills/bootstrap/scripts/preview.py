#!/usr/bin/env python3
"""Show what approval would do, before anyone approves it (issue #15). Writes no file and installs nothing.

    preview.py --profile project-profile.yaml --out DIR [--root PLUGIN_ROOT] [--full] [--json]

Three parts, each on its own so one that cannot run never hides the others:
  repos    `generate.py --dry-run`: per repo, the files grouped (Claude setup, CI, docs, decision records, app and
           config), the files left out and the `.gitignore` lines. On a re-run (the repo has a manifest): the files it
           would add, the ones whose content would change, the ones it keeps because a person edited them or they were
           there before Buildstrata (a `.buildstrata-new` copy goes beside each), and the stale ones, or that nothing
           would change.
  commands `stackpack.py plan --draft`: the project generators that would be offered after approval (a repo is
           offered when a part is `ready`; a `toolchain-missing` part is skipped, as `stackpack.py run` does, and does
           not hold the others back), and the parts that would not be, with why.
  machine  `install.py --dry-run --profile`: what the installer would add, what is already there (a real run checks
           those for updates), and what it could not resolve. `claude mcp list` health-checks the MCP servers
           configured on this machine, which starts them.
  project  the project-only language and framework items (ADR 0014) that go into each planned repo after generation
           (`make setup`), from the install plan, the answers and each repo's kind. Runs nothing.

A draft that passes `questionnaire.py check --ready` is enough; its `project` is derived from A1 as approval will.
Human output prints each part as soon as it is ready, so a slow machine part never hides the files. `--full` lists
every file; `--json` prints the structured preview. Exit 0 when the repos part ran, 1 when it did not (its problems
are printed), 2 on bad arguments.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import infra  # noqa: E402
import yaml  # noqa: E402
from generate import ADDITIONS, DEFAULT_ROOT, MANIFEST, STACK_QUESTION, GenerateError, additions_of, generate, platform_apps  # noqa: E402
from packs import fixed_choices  # noqa: E402
from questionnaire import approval_warnings, confirmed_answers  # noqa: E402
from render import RenderError  # noqa: E402
from stackpack import _see_installed_programs  # noqa: E402
from stackpack import load as load_packs_for_plan  # noqa: E402
from stackpack import plan as stack_plan  # noqa: E402

INSTALL = HERE.parents[1] / "install" / "scripts" / "install.py"
INSTALL_TIMEOUT = 240
GROUPS = (  # first match wins
    ("Claude setup", ("CLAUDE.md", "AGENTS.md", ".mcp.json", ".claude/", ".buildstrata/")),
    ("CI", (".github/", ".husky/")),
    ("Decision records", ("docs/adr/",)),
    ("Docs", ("docs/", "README.md", "CONTRIBUTING.md")),
)


def group_of(rel: str) -> str:
    for name, starts in GROUPS:
        if any(rel == s or rel.startswith(s) for s in starts):
            return name
    return "App and config"


def repos_part(profile_path: Path, out: Path, root: Path, templates=None) -> dict:
    try:
        report = generate(profile_path, out, root, templates, dry_run=True)
    except GenerateError as e:
        return {"error": list(e.problems)}
    except (RenderError, yaml.YAMLError, OSError, ValueError) as e:
        return {"error": [str(e)]}
    if not report.get("dry_run"):  # `unchanged` and the added/changed split exist only in a dry-run report
        return {"error": ["generate.py did not run as a dry run"]}
    repos = []
    for r in report["repos"]:
        base = out / r["path"]
        groups: dict[str, int] = {}
        for rel in r["written"]:
            groups[group_of(rel)] = groups.get(group_of(rel), 0) + 1
        unchanged = set(r.get("unchanged", []))
        repos.append(
            {
                "name": r["name"],
                "path": r["path"],
                "new_repo": not r["existed"],
                "rerun": (base / MANIFEST).is_file(),
                "files": len(r["written"]),
                "groups": groups,
                "added": [f for f in r["written"] if not (base / f).exists()],
                "changed": [f for f in r["written"] if (base / f).exists() and f not in unchanged],
                "unchanged": len(unchanged),
                "kept": r["kept"],
                "stale": r["stale"],
                "skipped": r["skipped"],
                "held": r.get("held", []),
                "all_files": sorted(r["written"]),
            }
        )
    return {"repos": repos, "gitignore": report.get("gitignore", [])}


def commands_part(profile_path: Path, root: Path, out: Path) -> dict:
    try:
        profile, packs = load_packs_for_plan(profile_path, root, draft_ok=True)
        entries = stack_plan(profile, packs, out)
    except (GenerateError, OSError, ValueError, yaml.YAMLError) as e:
        return {"error": "; ".join(getattr(e, "problems", None) or [str(e)])}
    by_repo: dict[str, list[dict]] = {}
    for e in entries:
        by_repo.setdefault(e["name"], []).append(e)
    offered, other, missing = [], [], []
    for parts in by_repo.values():
        for e in parts:
            if e["status"] == "ready":  # a part whose toolchain is missing is skipped by `run`, not a reason to wait
                offered.append(e)
            elif e["status"] == "no-pack":
                if e["kind"] in STACK_QUESTION and (e["kind"] != "infra" or infra.unserved(profile)):
                    missing.append(e | {"by_hand": e["kind"] in (profile.get("by_hand") or [])})
            elif e["status"] not in ("none", "template"):
                other.append(e)
    added = [
        {"name": repo["name"], "prefix": prefix, "adds": ADDITIONS[name]}
        for repo in profile.get("repos") or []
        for name, prefix in additions_of(repo, profile)
    ]
    platforms = platform_apps(profile)
    return {
        "offered": offered,
        "not_offered": other,
        "missing": missing,
        "added": added,
        "platforms": platforms,
        "checks": [e for e in entries if e.get("checks")],
    }


NO_STARTER = "No tested starter, so nothing is created for it unless you choose how."
BY_HAND = "No tested starter. You chose to create it by hand; the README says so."

NO_PLATFORM = "Not generated: you create it with the platform's own tool. The README says so."


def missing_text(c: dict) -> list[str]:
    """The parts no tested starter serves, with the text the person typed (#119)."""
    where = lambda e: e["name"] + (f"/{e['prefix'].rstrip('/')}" if e["prefix"] else "")  # noqa: E731
    lines = ["Added to another app, with no repo or folder of its own"] if c.get("added") else []
    lines += [f"  {where(e)}: {e['adds']}. Claude adds it once that app is created." for e in c.get("added") or []]
    lines += ["Parts with no tested starter"] if c.get("missing") or c.get("platforms") else []
    for e in c.get("missing") or []:
        lines.append(f"  {where(e)}: {e['stack']}. " + (BY_HAND if e.get("by_hand") else NO_STARTER))
    lines += [f"  Platform: {name}. {NO_PLATFORM}" for name in c.get("platforms") or []]
    return lines


def machine_part(profile_path: Path) -> dict:
    cmd = [sys.executable, "-I", str(INSTALL), "--dry-run", "--profile", str(profile_path), "--json"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=INSTALL_TIMEOUT, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"error": f"the install preview took longer than {INSTALL_TIMEOUT} s"}
    except (OSError, subprocess.SubprocessError) as e:
        return {"error": f"the install preview could not run: {e}"}
    if p.returncode == 2 or not p.stdout.strip():
        return {"error": (p.stderr.strip() or "the install preview gave no answer").splitlines()[-1]}
    try:
        r = json.loads(p.stdout.strip().splitlines()[-1])
    except ValueError:
        return {"error": "the install preview printed something unexpected"}
    return {k: r.get(k, []) for k in ("would_install", "skipped", "synced", "manual", "failed")}


def project_part(profile_path: Path) -> dict:
    """{repo path: [item names]} for the project-only items each planned repo gets after generation."""
    try:
        sys.path.append(str(INSTALL.parent))
        import install  # noqa: PLC0415  (only this part needs it)

        profile = yaml.safe_load(profile_path.read_text()) or {}
        plan = json.loads((INSTALL.parents[1] / "install-set.json").read_text())
    except (OSError, ValueError, yaml.YAMLError, ImportError) as e:
        return {"error": f"could not read the install plan or the profile: {e}"}
    answers = profile.get("answers") or {}
    items = install.project_items(plan, answers)
    out = {}
    for r in profile.get("repos") or []:
        if not isinstance(r, dict):
            continue
        held = install.repo_parts(r.get("kind"), answers) or set()
        out[str(r.get("path") or r.get("name"))] = [item["name"] for item, parts in items if held & parts]
    return {"repos": out}


def project_text(m: dict) -> list[str]:
    lines = ["Into the repos, by the install step after generation (on another machine, `make setup` in that repo)"]
    if "error" in m:
        return lines + [f"  Could not preview it: {m['error']}"]
    if not m["repos"]:
        return lines + ["  No repos planned yet"]
    for path, names in m["repos"].items():
        lines.append(f"  {path}: {', '.join(names) if names else 'nothing'}")
    return lines


def _names(items: list[str], limit: int | None = 5) -> str:
    if limit is None or len(items) <= limit:
        return ", ".join(items)
    return ", ".join(items[:limit]) + f" and {len(items) - limit} more"


def repos_text(part: dict, full: bool = False) -> list[str]:
    lines = ["Repos and files"]
    if "error" in part:
        return lines + ["  Could not preview the files:"] + [f"  - {x}" for x in part["error"]]
    for r in part["repos"]:
        groups = ", ".join(f"{n} {name.lower()}" for name, n in sorted(r["groups"].items(), key=lambda kv: -kv[1]))
        kind = "new repo" if r["new_repo"] else ("re-run" if r["rerun"] else "existing folder")
        lines.append(f"  {r['name']} ({r['path']}, {kind}): {r['files']} files: {groups}")
        if r["rerun"]:
            if not (r["added"] or r["changed"] or r["kept"] or r["stale"]):
                lines.append("    nothing would change")
            if r["added"]:
                lines.append(f"    added: {_names(r['added'], None if full else 5)}")
            if r["changed"]:
                lines.append(f"    changed: {_names(r['changed'], None if full else 5)}")
            if r["unchanged"]:
                lines.append(f"    unchanged: {r['unchanged']}")
        if r["kept"]:  # every one, always: these are the person's files
            lines.append(
                "    kept, edited by a person or there before Buildstrata (a .buildstrata-new copy goes beside each): "
                + _names(r["kept"], None)
            )
        if r["stale"]:
            lines.append(f"    stale, no longer produced (left on disk): {_names(r['stale'], None)}")
        for h in r["held"]:
            lines.append(f"    starter held back, an app is already there: {h}")
        if r["skipped"]:
            lines.append(f"    left out: {_names(r['skipped'], None) if full else len(r['skipped'])}")
        if full:
            lines += [f"      {f}" for f in r["all_files"]]
    if part.get("gitignore"):
        lines.append(f"  .gitignore of this folder gets: {' '.join(part['gitignore'])}")
    return lines


def fixed_part(profile_path: Path, root: Path, out: Path | None = None) -> dict:
    """What each repo's stack pack sets whatever the answers say (ADR 0040), by repo and part."""
    try:
        profile, loaded = load_packs_for_plan(profile_path, root, draft_ok=True)
        entries = stack_plan(profile, loaded, out or profile_path.parent)
    except (GenerateError, OSError, ValueError, yaml.YAMLError) as e:
        return {"error": "; ".join(getattr(e, "problems", None) or [str(e)])}
    repos: dict[str, list[str]] = {}
    for e in entries:
        pack = loaded.get(e.get("pack") or "")
        if pack is None:
            continue
        choices = fixed_choices(pack)
        if choices:
            where = e["name"] + (f"/{e['prefix'].rstrip('/')}" if e.get("prefix") else "")
            repos.setdefault(e["name"], []).append(f"{where} ({pack['id']}): " + "; ".join(choices))
    return {"repos": repos}


def fixed_text(f: dict) -> list[str]:
    lines = ['Fixed by the stack packs; any that differs from the requirements goes under "Not as written in the requirements"']
    if "error" in f:
        return lines + [f"  Could not preview them: {f['error']}"]
    rows = [row for repo in f["repos"].values() for row in repo]
    return lines + ([f"  {row}" for row in rows] or ["  None"])


def commands_text(c: dict) -> list[str]:
    lines = ["Generators offered after approval (Step 9 shows them again and asks before running any)"]
    if "error" in c:
        return lines + [f"  Could not preview them: {c['error']}"]
    if not c["offered"]:
        lines.append("  None")
    for e in c["offered"]:
        where = e["name"] + (f"/{e['prefix'].rstrip('/')}" if e.get("prefix") else "")
        made = ", made for this project" if e.get("project") else ""
        lines.append(f"  {where} ({e.get('pack')}{made}): " + " && ".join(e["commands"]))
    for e in c["not_offered"]:
        where = e["name"] + (f"/{e['prefix'].rstrip('/')}" if e.get("prefix") else "")
        if e["status"] == "toolchain-missing":
            why = "; ".join(e.get("missing") or [])
        else:
            why = ""
        lines.append(f"  Not offered: {where} ({e.get('pack')}, {e['status']}){': ' + why if why else ''}")
    if c.get("checks"):
        lines.append("Checks of the apps made for this project, run after they are created, with the same yes")
    for e in c.get("checks") or []:
        where = e["name"] + (f"/{e['prefix'].rstrip('/')}" if e.get("prefix") else "")
        lines.append(
            f"  {where} ({e['pack']}, not a tested starter{', recorded as passed' if e.get('checked') else ''}): "
            + " && ".join(e["checks"])
        )
    return lines


def install_total_text(machine: dict, project: dict) -> list[str]:
    """One count of what the install step (Step 10) installs: this machine's items and each repo's project-only ones.
    "Would install (0)" for the machine alone read as nothing, then the install step added four plugins (#152)."""
    if "error" in machine or "error" in project:
        return []
    here = len(machine["would_install"])
    repos = sum(len(names) for names in project.get("repos", {}).values())
    return [f"The install step would install {here + repos}: {here} on this machine, {repos} into the repos"]


def machine_text(m: dict) -> list[str]:
    lines = ["On this machine"]
    if "error" in m:
        return lines + [f"  Could not preview it: {m['error']}"]
    lines.append(f"  Would install on this machine ({len(m['would_install'])}): {_names(m['would_install'], 8) or 'nothing'}")
    if m["skipped"]:
        lines.append(f"  Already there, checked for updates on a real run: {len(m['skipped'])}")
    if m.get("synced"):  # loads already, from the person's Claude account (ADR 0020)
        lines.append(f"  Synced from your Claude account, not installed again: {_names(m['synced'], 8)}")
    for f in m["failed"]:
        lines.append(f"  Cannot install {f.get('item')}: {f.get('error')}")
    if m["manual"]:
        lines.append(f"  Steps only you can do: {len(m['manual'])}")
    return lines


def preview(profile_path, out, root=DEFAULT_ROOT, templates=None) -> dict:
    profile_path, out, root = Path(profile_path), Path(out), Path(root)
    return {
        "repos": repos_part(profile_path, out, root, templates),
        "commands": commands_part(profile_path, root, out),
        "machine": machine_part(profile_path),
        "project": project_part(profile_path),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Preview what approval would create, install and change")
    ap.add_argument("--profile", required=True, help="the workspace's project-profile.yaml (a ready draft is enough)")
    ap.add_argument("--out", required=True, help="the folder the repos would be created in (normally the workspace)")
    ap.add_argument("--root", default=str(DEFAULT_ROOT), help="plugin root")
    ap.add_argument("--full", action="store_true", help="list every file of every repo")
    ap.add_argument("--json", action="store_true", help="print the structured preview as JSON")
    args = ap.parse_args(argv)
    # the same search path as `stackpack.py plan` and the programs step: the preview saw macOS's or Homebrew's older
    # Node and said the web app could not be generated, while the plan a minute later said ready (#102, #103)
    _see_installed_programs()
    profile, out, root = Path(args.profile), Path(args.out), Path(args.root)
    if args.json:
        p = preview(profile, out, root)
        print(json.dumps(p, ensure_ascii=False, indent=2))
        return 1 if "error" in p["repos"] else 0
    repos = repos_part(profile, out, root)
    print("\n".join(repos_text(repos, args.full)), flush=True)
    warnings = approval_warnings(confirmed_answers(yaml.safe_load(profile.read_text()) or {}))
    if warnings:  # #152 point 4: the summary says it too
        print("\n".join(["Before you approve:"] + [f"  {w}" for w in warnings]), flush=True)
    print("\n".join(fixed_text(fixed_part(profile, root, out))), flush=True)
    commands = commands_part(profile, root, out)
    print("\n".join(missing_text(commands) + commands_text(commands)), flush=True)
    machine, project = machine_part(profile), project_part(profile)
    print("\n".join(install_total_text(machine, project) + machine_text(machine) + project_text(project)), flush=True)
    return 1 if "error" in repos else 0


if __name__ == "__main__":
    sys.exit(main())
