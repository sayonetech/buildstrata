#!/usr/bin/env python3
"""Run a stack pack's project generator, after consent (ADR 0009). The only code here that runs third-party code.

    stackpack.py plan --profile project-profile.yaml --out DIR
    stackpack.py run  --profile project-profile.yaml --out DIR --repo NAME --yes

`plan` changes nothing. It prints `{"repos": [...]}` with one entry per part of each generated repo: `name`, `path`,
`prefix`, `pack`, `status` (ready, no-pack, toolchain-missing, done, template, none), `toolchain_ok`, `missing`
and `commands`, the exact commands `run` would start.

`run` runs the generator of every `ready` part of one repo in a fresh temp folder, then copies the result into the
repo. A file the repo already has is never overwritten; files matched by `create.drop`, symlinks, `.git` and
`.buildstrata` are never copied. It writes `<prefix>.buildstrata/stack.json`, so a part is only generated once, and
prints `{"repo": NAME, "parts": [{"prefix": ..., <the marker>}]}`.

Exit codes: 0 done; 1 a generator failed (that part copies nothing); 2 refused before running anything (no `--yes`,
toolchain missing, profile or repo not usable); 3 already done.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from fnmatch import fnmatchcase
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import yaml  # noqa: E402
from generate import (  # noqa: E402
    DEFAULT_ROOT,
    MANIFEST,
    UNSAFE_PARTS,
    GenerateError,
    _write,
    load_stack_packs,
    packs_of,
    parts_of,
    preflight,
    validate,
)
from packs import NAME  # noqa: E402
from questionnaire import load_yaml_file  # noqa: E402

MARKER = ".buildstrata/stack.json"
TIMEOUT = 900
DOTTED = re.compile(r"\d+(?:\.\d+)+")
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


class GeneratorFailed(Exception):
    pass


# ---- toolchain --------------------------------------------------------------------------------------------


def _version(text: str) -> tuple[int, ...]:
    parts = tuple(int(p) for p in text.split("."))
    return parts + (0,) * (4 - len(parts))


def _floor_problems(toolchain: dict) -> list[str]:
    check, floor = toolchain["check"], toolchain["floor"]
    shown, needs = shlex.join(check), " or ".join(floor)
    try:
        with tempfile.TemporaryDirectory() as tmp:  # where the generator runs: no project's version file applies
            done = subprocess.run(check, cwd=tmp, check=False, timeout=60, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except FileNotFoundError:
        return [f"{check[0]} is not installed (needs version {needs})"]
    except (OSError, subprocess.TimeoutExpired) as e:
        return [f"`{shown}` could not run: {e}"]
    match = DOTTED.search(done.stdout)
    if done.returncode != 0 or not match:
        return [f"`{shown}` printed no version (needs {needs})"]
    found, floors = _version(match.group()), [_version(f) for f in floor]
    if any(found[0] == f[0] and found >= f for f in floors) or found[0] > max(f[0] for f in floors):
        return []
    return [f"`{shown}` found {match.group()}; needs {needs}"]


def _program(argv: list[str]) -> str:
    """The program an argv starts, looking past `env VAR=value`."""
    rest = argv
    if rest[0] == "env":
        rest = rest[1:]
        while rest and ASSIGNMENT.match(rest[0]):
            rest = rest[1:]
    return rest[0] if rest else argv[0]


def toolchain_problems(pack: dict) -> list[str]:
    """Why this machine cannot run the pack's generator; [] when it can."""
    problems = _floor_problems(pack["toolchain"])
    create = pack["create"]
    programs = [_program(a) for a in create.get("run", []) + create.get("after", [])]
    problems += [f"{p} is not installed" for p in dict.fromkeys(programs) if p != NAME and not shutil.which(p)]
    return list(dict.fromkeys(problems))


# ---- plan -------------------------------------------------------------------------------------------------


def project_name(repo: dict, prefix: str) -> str:
    """`{name}`: the repo folder, or the part kind of an apps repo; only [a-z0-9-] and never read as an option."""
    raw = prefix.rstrip("/").rsplit("/", 1)[-1] if prefix else Path(repo["path"]).name
    return re.sub(r"[^a-z0-9-]", "-", raw.lower()).lstrip("-") or "app"


def commands_of(pack: dict, name: str) -> tuple[list[list[str]], list[list[str]]]:
    """(create.run, create.after) with `{name}` filled in."""
    create = pack["create"]
    return [[name if e == NAME else e for e in argv] for argv in create.get("run", [])], create.get("after", [])


def entry(repo: dict, out: Path, prefix: str, pack: dict | None) -> dict:
    item = {"name": repo["name"], "path": repo["path"], "prefix": prefix, "pack": None, "status": "no-pack"}
    item.update(toolchain_ok=True, missing=[], commands=[])
    if pack is None:
        return item
    item["pack"] = pack["id"]
    kind = pack["create"]["kind"]
    if (out / repo["path"] / prefix / MARKER).is_file():
        item["status"] = "done"
    elif kind != "generator":
        item["status"] = kind
    else:
        item["missing"] = toolchain_problems(pack)
        item["toolchain_ok"] = not item["missing"]
        item["status"] = "toolchain-missing" if item["missing"] else "ready"
    if kind == "generator":
        run, after = commands_of(pack, project_name(repo, prefix))
        item["commands"] = [shlex.join(a) for a in run + after]
    return item


def load(profile_path: Path, root: Path) -> tuple[dict, dict]:
    """(profile, packs), checked the way generation checks them."""
    profile = load_yaml_file(profile_path)
    if problems := validate(profile, root):
        raise GenerateError(problems)
    return profile, load_stack_packs(root)


def plan(profile: dict, packs: dict, out: Path) -> list[dict]:
    entries = []
    for repo in profile["repos"]:
        served = {prefix: pack for pack, prefix in packs_of(repo, profile, packs)}
        entries += [entry(repo, out, prefix, served.get(prefix)) for _, prefix in parts_of(repo, profile)]
    return entries


# ---- run --------------------------------------------------------------------------------------------------


def execute(argv: list[str], cwd: Path) -> None:
    shown = shlex.join(argv)
    try:
        # the generator's own output goes to stderr: stdout is our JSON
        done = subprocess.run(argv, cwd=cwd, check=False, timeout=TIMEOUT, stdin=subprocess.DEVNULL, stdout=sys.stderr)
    except subprocess.TimeoutExpired as e:
        raise GeneratorFailed(f"`{shown}` did not finish within {TIMEOUT} seconds") from e
    except OSError as e:
        raise GeneratorFailed(f"`{shown}` could not start: {e}") from e
    if done.returncode != 0:
        raise GeneratorFailed(f"`{shown}` failed with exit code {done.returncode}")


def dropped_by(rel: str, patterns: list[str]) -> bool:
    parts = rel.split("/")
    for pattern in patterns:
        if pattern.endswith("/**"):  # that folder, at any depth
            folder = pattern[: -len("/**")]
            n = folder.count("/") + 1
            if any(fnmatchcase("/".join(parts[i : i + n]), folder) for i in range(len(parts) - n)):
                return True
        elif fnmatchcase(rel, pattern) or ("/" not in pattern and fnmatchcase(parts[-1], pattern)):
            return True
    return False


def _blocked(base: Path, rel: str) -> bool:
    """True when `rel` must not be written under `base`: it exists, or a parent is a symlink or a file."""
    cur = base
    *parents, last = rel.split("/")
    for part in parents:
        cur = cur / part
        if cur.is_symlink() or (cur.exists() and not cur.is_dir()):
            return True
    return os.path.lexists(cur / last)


def copy_project(project: Path, dest: Path, drop: list[str]) -> tuple[list[str], list[str]]:
    """Copy what the generator made into `dest` without overwriting anything. Returns (copied, dropped) relpaths."""
    copied, dropped = [], []
    for folder, dirs, files in os.walk(project):  # never follows a symlinked folder
        here = Path(folder)
        for d in list(dirs):
            rel = (here / d).relative_to(project).as_posix()
            if d.rstrip(" .").casefold() in UNSAFE_PARTS:  # a generator must never reach the repo's git hooks
                dirs.remove(d)
                dropped.append(rel + "/")
            elif (here / d).is_symlink():
                dirs.remove(d)
                dropped.append(rel)
        for name in files:
            src = here / name
            rel = src.relative_to(project).as_posix()
            if (
                src.is_symlink()
                or not src.is_file()
                or name.casefold() in UNSAFE_PARTS
                or ".buildstrata" in rel.casefold().split("/")
                or dropped_by(rel, drop)
                or _blocked(dest, rel)
            ):
                dropped.append(rel)
                continue
            data = src.read_bytes()
            executable = data.startswith(b"#!") or src.stat().st_mode & 0o111
            _write(dest / rel, data, 0o755 if executable else 0o644)
            copied.append(rel)
    return sorted(copied), sorted(dropped)


def run_part(repo: dict, dest: Path, prefix: str, pack: dict) -> dict:
    """Generate one part and write its marker. Raises GeneratorFailed before anything is copied."""
    name = project_name(repo, prefix)
    run, after = commands_of(pack, name)
    tmp = Path(tempfile.mkdtemp())
    try:
        for argv in run:
            execute(argv, tmp)
        project = tmp / name
        if project.is_symlink() or not project.is_dir():
            raise GeneratorFailed(f"`{shlex.join(run[-1])}` made no folder named {name}")
        for argv in after:
            execute(argv, project)
        copied, dropped = copy_project(project, dest, pack["create"].get("drop", []))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    marker = {"pack": pack["id"], "run": run, "after": after, "copied": copied, "dropped": dropped}
    marker["date"] = datetime.date.today().isoformat()
    _write(dest / MARKER, json.dumps(marker, indent=2) + "\n", 0o644)
    return marker


def run_repo(profile: dict, packs: dict, out: Path, name: str) -> int:
    repo = next((r for r in profile["repos"] if r["name"] == name), None)
    if repo is None:
        raise GenerateError(f"--repo {name}: not in the profile; it lists " + ", ".join(r["name"] for r in profile["repos"]))
    repo_dir = out / repo["path"]
    if not (repo_dir / MANIFEST).is_file():
        raise GenerateError(f"{repo_dir}: not generated yet; run generate.py first")
    served = [(pack, prefix) for pack, prefix in packs_of(repo, profile, packs) if pack["create"]["kind"] == "generator"]
    if problems := preflight(out, repo_dir, [prefix + MARKER for _, prefix in served]):
        raise GenerateError(problems)
    pending = [(pack, prefix) for pack, prefix in served if not (repo_dir / prefix / MARKER).is_file()]
    if served and not pending:
        print(f"{name}: already generated ({MARKER} is there)", file=sys.stderr)
        return 3
    # every part is checked before the first one runs
    if missing := [f"{pack['id']}: {p}" for pack, _ in pending for p in toolchain_problems(pack)]:
        raise GenerateError(missing)
    parts, status = [], 0
    for pack, prefix in pending:
        try:
            parts.append({"prefix": prefix, **run_part(repo, repo_dir / prefix, prefix, pack)})
        except (GeneratorFailed, GenerateError, OSError) as e:
            print(f"{name}: {pack['id']}: {e}", file=sys.stderr)
            status = 1
            break
    print(json.dumps({"repo": name, "parts": parts}, ensure_ascii=False, indent=2))
    return status


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run a stack pack's project generator, after consent")
    sub = ap.add_subparsers(dest="action", required=True)
    for action in ("plan", "run"):
        cmd = sub.add_parser(action)
        cmd.add_argument("--profile", required=True, help="the workspace's project-profile.yaml")
        cmd.add_argument("--out", required=True, help="the folder generate.py wrote the repos into")
        cmd.add_argument("--root", default=str(DEFAULT_ROOT), help="plugin root (data/, defaults/, stack-packs/)")
        if action == "run":
            cmd.add_argument("--repo", required=True, help="the repo's name in the profile")
            cmd.add_argument("--yes", action="store_true", help="the person has seen the commands and agreed")
    args = ap.parse_args(argv)
    if args.action == "run" and not args.yes:
        print("run needs --yes: show the commands from `plan` and ask the person first", file=sys.stderr)
        return 2
    try:
        profile, packs = load(Path(args.profile), Path(args.root))
        out = Path(args.out)
        if args.action == "run":
            return run_repo(profile, packs, out, args.repo)
        print(json.dumps({"repos": plan(profile, packs, out)}, ensure_ascii=False, indent=2))
        return 0
    except GenerateError as e:
        for p in e.problems:
            print(p, file=sys.stderr)
        return 2
    except (yaml.YAMLError, OSError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
