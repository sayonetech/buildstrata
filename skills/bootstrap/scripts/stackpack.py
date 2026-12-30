#!/usr/bin/env python3
"""Run a stack pack's project generator, after consent (ADR 0009). The only code here that runs third-party code.

    stackpack.py plan --profile project-profile.yaml --out DIR
    stackpack.py run  --profile project-profile.yaml --out DIR --repo NAME --yes
    stackpack.py check  --profile project-profile.yaml --out DIR --repo NAME --yes
    stackpack.py notice --profile project-profile.yaml --out DIR

`plan` changes nothing; with `--draft` it also accepts a draft profile that passes the ready check (the preview
bootstrap shows before approval). It prints `{"repos": [...]}` with one entry per part of each generated repo: `name`, `path`,
`prefix`, `pack`, `status` (ready, no-pack, toolchain-missing, app-exists, done, template, none), `toolchain_ok`, `missing`
and `commands`, the exact commands `run` would start.

A part with no marker whose folder already has a `pyproject.toml`, `package.json`, `manage.py`, `Gemfile`, `pom.xml`,
`build.gradle`, `build.gradle.kts`, `go.mod`, `Cargo.toml`, `pubspec.yaml` or `composer.json` is `app-exists`: it is
never run. A `template` pack has
nothing to run (generate.py writes its starter), so it is `app-exists` only when generate.py holds that starter back:
there is an app file, and the manifest lists none of the starter's files for the part. Once the manifest records that
decision, `plan` follows the record.

`run` runs the generator of every `ready` part of one repo in a fresh temp folder (with `create.cwd: project`, in an
empty folder named after the project inside it), then copies that project folder into the
repo. A file the repo already has is never overwritten. Never copied: symlinks, `.git`, what `create.drop` matches,
and, whatever the pack says, `.claude/`, `.github/`, `.buildstrata/`, `.husky/`, AGENTS.md, CLAUDE.md, .mcp.json and
.pnpmfile.cjs / .mjs, all at any depth. A part that fails leaves the repo as it was. It writes
`<prefix>.buildstrata/stack.json`, so a part is only generated once, and prints
`{"repo": NAME, "parts": [{"prefix": ..., <the marker>}], "skipped": [{"prefix", "pack", "missing"}]}`: a part whose
toolchain is missing is skipped (and named on stderr) while the others run; only when no pending part can run is
the repo refused (exit 2).

`check` runs the commands of each part made for this project (ADR 0047): install, format, build, test, lint and
typecheck, then it starts the app and waits for its health check. It stops at the first that fails, records the result in
`<prefix>.buildstrata/check.json`, and `notice` puts a failure in the README. It prints
`{"repo": NAME, "parts": [{"prefix", "pack", "passed", "failed", "error"}]}`.

`notice` runs nothing. It writes, at the top of each repo's README, which apps are not created yet, what this machine
is missing for each and the command that finishes it, and takes that out once they are there (#122). A `run`
that did not fail does the same for its repo. A README a person edited gets the new text only inside the notice's own markers. It prints
`{"unfinished": [{"repo", "prefix", "pack", "missing"}], "not_written": [README paths]}`.

Exit codes: 0 done; 1 a generator failed (that part copies nothing), or a check did; 2 refused before running anything (no `--yes`,
every pending part's toolchain missing, profile or repo not usable); 3 already done, or the app is already there.
"""

from __future__ import annotations

import argparse
import contextlib
import datetime
import http.client
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import tomllib
import urllib.request
from fnmatch import fnmatchcase
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import yaml  # noqa: E402
from generate import (  # noqa: E402
    ADDITIONS,
    DEFAULT_ROOT,
    MANIFEST,
    UNSAFE_PARTS,
    GenerateError,
    _write,
    additions_of,
    app_file,
    digest,
    drop_same_copies,
    holds_back,
    load_stack_packs,
    packs_of,
    part_stack,
    parts_of,
    preflight,
    validate,
    written,
)
from packs import NAME, NAME_DROP, PROTECTED_FOLDERS, chosen_edits, extra_commands  # noqa: E402
from questionnaire import confirmed_answers, load_yaml_file  # noqa: E402

MARKER = ".buildstrata/stack.json"
CHECKED = ".buildstrata/check.json"  # what `check` found, and what `check --added` recorded
CHECKS = ("install", "format", "build", "test", "lint", "typecheck")
START_TIMEOUT = 120


def _see_installed_programs() -> None:
    """Programs the install step just put in place (uv, nvm's Node, pnpm, rustup) are in folders a new shell adds
    to PATH; this process started before that. Use the same search path as that step (ADR 0024), the person's own
    PATH first, so the plan and the generators find them without a new terminal."""
    sys.path.insert(0, str(HERE.parents[1] / "install" / "scripts"))
    try:
        from programs import search_path  # noqa: PLC0415 (only here: the install skill is optional for tests)
    except ImportError:
        return
    os.environ["PATH"] = search_path()


MARKER_FORMAT = 1  # the marker stays in the person's repo: bump this when its keys change meaning
TIMEOUT = 900
# never taken from a generator, whatever the pack's `drop` says: the agent setup and CI are our layer, and git hooks
# and pnpm's install hook are code that runs without being asked for
FOLDER_DROP = tuple(f"{name}/**" for name in PROTECTED_FOLDERS)  # at any depth
DOTTED = re.compile(r"\d+(?:\.\d+)+")
# a JDK's first release of a feature version has no dot: `openjdk version "25"`
JAVA_VERSION = re.compile(r'version "(\d+(?:\.\d+)*)')
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")


class GeneratorFailed(Exception):
    pass


# ---- toolchain --------------------------------------------------------------------------------------------


def _version(text: str) -> tuple[int, ...]:
    parts = tuple(int(p) for p in text.split("."))
    return parts + (0,) * (4 - len(parts))


def _floor_problems(toolchain: dict) -> list[str]:
    check, floor = toolchain["check"], toolchain["floor"]
    # a python-uv check lists the interpreters uv can use (installed or downloadable), highest first
    what = "Python" if toolchain["name"] == "python-uv" else "version"
    shown, needs = shlex.join(check), f"{what} " + " or ".join(floor)
    try:
        with tempfile.TemporaryDirectory() as tmp:  # where the generator runs: no project's version file applies
            done = subprocess.run(check, cwd=tmp, check=False, timeout=60, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    except FileNotFoundError:
        return [f"{check[0]} is not installed (needs {needs})"]
    except (OSError, subprocess.TimeoutExpired) as e:
        return [f"`{shown}` could not run: {e}"]
    # `java -version` prints to stderr; the JVM's "Picked up JAVA_TOOL_OPTIONS: ..." line there may hold an address
    errors = "\n".join(line for line in done.stderr.splitlines() if not line.startswith("Picked up "))
    patterns = (JAVA_VERSION, DOTTED) if toolchain["name"] == "java-maven" else (DOTTED,)
    match = next((m for p in patterns for text in (done.stdout, errors) if (m := p.search(text))), None)
    if done.returncode != 0 or not match:
        return [f"`{shown}` printed no version (needs {needs})"]
    version = match.group(match.lastindex or 0)
    found, floors = _version(version), [_version(f) for f in floor]
    if any(found[0] == f[0] and found >= f for f in floors) or found[0] > max(f[0] for f in floors):
        return []
    return [f"`{shown}` found {version}; needs {needs}"]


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
    for p in dict.fromkeys(programs):
        # a relative path such as `.gemhome/bin/rails` is made by an earlier step, so there is nothing to look up yet
        installed_later = "/" in p and not os.path.isabs(p)
        if p != NAME and not installed_later and not shutil.which(p):
            problems.append(f"{p} is not installed")
    return list(dict.fromkeys(problems))


# ---- plan -------------------------------------------------------------------------------------------------


def project_name(repo: dict, prefix: str) -> str:
    """`{name}`: the repo folder, or the part kind of an apps repo; only [a-z0-9-] and never read as an option."""
    raw = prefix.rstrip("/").rsplit("/", 1)[-1] if prefix else Path(repo["path"]).name
    return re.sub(r"[^a-z0-9-]", "-", raw.lower()).lstrip("-") or "app"


def commands_of(pack: dict, name: str, answers: dict | None = None) -> tuple[list[list[str]], list[list[str]]]:
    """(create.run, create.after plus the create.extras the answers call for) with `{name}` filled in."""
    create = pack["create"]
    after = create.get("after", []) + extra_commands(pack, answers or {})
    return [[name if e == NAME else e for e in argv] for argv in create.get("run", [])], after


def entry(repo: dict, out: Path, prefix: str, pack: dict | None, answers: dict | None = None) -> dict:
    item = {"name": repo["name"], "path": repo["path"], "prefix": prefix, "pack": None, "status": "no-pack"}
    item.update(toolchain_ok=True, missing=[], commands=[])
    if pack is None:
        return item
    item["pack"] = pack["id"]
    if pack.project:  # what `check` runs, to show before the yes: always, as check.json may come from someone else
        checks = [shlex.join(argv) for argv in check_commands(pack, _repo_pins(out / repo["path"]))]
        item.update(project=True, checks=checks, checked=passed_before(out / repo["path"], prefix))
    kind = pack["create"]["kind"]
    if (out / repo["path"] / prefix / MARKER).is_file():
        item["status"] = "done"
    elif kind == "template" and holds_back(out / repo["path"], prefix, pack):
        item["status"] = "app-exists"
    elif kind != "generator":
        item["status"] = kind
    elif app_file(out / repo["path"] / prefix, written(out / repo["path"], prefix), pack):  # a pack may ship pom.xml
        item["status"] = "app-exists"
    else:
        item["missing"] = toolchain_problems(pack)
        item["toolchain_ok"] = not item["missing"]
        item["status"] = "toolchain-missing" if item["missing"] else "ready"
    if kind == "generator":
        run, after = commands_of(pack, project_name(repo, prefix), answers)
        first = [install] if (install := install_tools(pack, _repo_pins(out / repo["path"]))) else []
        item["commands"] = [shlex.join(a) for a in first + run + after]
    return item


def load(profile_path: Path, root: Path, draft_ok: bool = False) -> tuple[dict, dict]:
    """(profile, packs), checked the way generation checks them (a dry run's way with draft_ok)."""
    profile = load_yaml_file(profile_path)
    if problems := validate(profile, root, draft_ok=draft_ok):
        raise GenerateError(problems)
    return profile, load_stack_packs(root, profile_path.resolve().parent)


def plan(profile: dict, packs: dict, out: Path) -> list[dict]:
    entries = []
    for repo in profile["repos"]:
        served = {prefix: pack for pack, prefix in _served(repo, profile, packs, out)}
        answers = confirmed_answers(profile)
        for kind, prefix in parts_of(repo, profile):
            named = {"kind": kind, "stack": part_stack(repo, profile, kind)}
            item = entry(repo, out, prefix, served.get(prefix), answers) | named
            if kind == "infra" and item["status"] == "no-pack" and _infra_starter(profile):
                item["status"] = "template"  # generate.py writes the infrastructure starter: nothing to run or ask (#152)
            entries.append(item)
    return entries


def _infra_starter(profile: dict) -> bool:
    """True when the Terraform starter writes this project's infrastructure code (generation.md, ADR 0025)."""
    import infra  # here, not at the top: infra.py imports the renderer, which plan needs only for this

    f1 = infra._value(confirmed_answers(profile), "F1")
    return bool(f1) and not f1.startswith("Manual") and infra.unserved(profile) is None


# ---- notice -----------------------------------------------------------------------------------------------

NOTICE_START, NOTICE_END = "<!-- buildstrata:unfinished -->", "<!-- /buildstrata:unfinished -->"
NOTICE = re.compile(re.escape(NOTICE_START) + r".*?" + re.escape(NOTICE_END) + r"\n\n?", re.DOTALL)


def notice_text(items: list[dict]) -> str:
    """The README block naming the apps not created yet, or "" when there are none."""
    if not items:
        return ""
    lines = [NOTICE_START, "## Not finished yet", ""]
    for item in items:
        where = f"`{item['prefix'].rstrip('/')}`" if item["prefix"] else "The app in this repo"
        if item.get("failed"):
            made = " was made for this project, and" if item.get("project", True) else ":"
            lines.append(f"- {where} ({item['pack']}){made} `{item['failed']}` fails: {item['error']}")
            continue
        if item.get("adds"):
            lines.append(f"- {where} does not have {ADDITIONS[item['adds']]} yet.")
            continue
        why = "; ".join(item["missing"]) if item["missing"] else "its project generator has not run, or it failed"
        lines.append(f"- {where} ({item['pack']}) is not created yet: {why}.")
    if all(item.get("failed") for item in items):
        return "\n".join([*lines, "", "Fix it, then delete this section.", NOTICE_END, "", ""])
    lines += [
        "",
        "To finish: install what is missing, then run `/buildstrata:bootstrap` again in the workspace folder (the one with the"
        " original `project-profile.yaml`). It creates only what is missing and removes this notice. Until then the commands and CI"
        " steps of an app listed here are skipped with a message, or fail when it is the only app in the repo.",
        NOTICE_END,
        "",
        "",
    ]
    return "\n".join(lines)


def write_notice(repo_dir: Path, items: list[dict]) -> bool:
    """Bring the README's notice up to date. False when it could not be written: the person edited the README and it
    has no notice to replace, or the README or the manifest cannot be read. The manifest keeps saying who owns the file."""
    readme, manifest_path = repo_dir / "README.md", repo_dir / MANIFEST
    if readme.is_symlink() or manifest_path.is_symlink() or not readme.is_file() or not manifest_path.is_file():
        return not items
    try:
        text = readme.read_bytes().decode("utf-8")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        ours = manifest["files"].get("README.md") == digest(text)
    except (ValueError, KeyError, TypeError, AttributeError):  # not UTF-8, not JSON, or not our manifest
        return False
    bare, block = NOTICE.sub("", text), notice_text(items)
    if block and not ours and bare == text:
        return False
    at = bare.find("\n## ") + 1 or len(bare)
    new = bare[:at] + block + bare[at:]
    if new == text:
        return True
    _write(readme, new, 0o644)
    if ours:
        manifest["files"]["README.md"] = digest(new)
        _write(manifest_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n", 0o644)
    return True


def notice(profile: dict, packs: dict, out: Path, only: str | None = None) -> dict:
    """Write each generated repo's notice from what `plan` says now."""
    found, not_written = [], []
    entries = plan(profile, packs, out)
    for repo in profile["repos"]:
        repo_dir = out / repo["path"]
        if (only and repo["name"] != only) or not (repo_dir / MANIFEST).is_file():
            continue
        items = [e for e in entries if e["name"] == repo["name"] and e["status"] in ("ready", "toolchain-missing")]
        items += failed_checks(repo, repo_dir, profile, packs) + not_added(repo, repo_dir, profile)
        found += [
            {"repo": repo["name"], **{k: e[k] for k in ("prefix", "pack", "missing", "failed", "error", "adds") if k in e}} for e in items
        ]
        if not write_notice(repo_dir, items):
            not_written.append(f"{repo['path']}/README.md")
    return {"unfinished": found, "not_written": not_written}


# ---- check ------------------------------------------------------------------------------------------------


NOTHING_CHECKED = 3  # exit code of `check` when no app of the repo is ours to check: neither passed nor failed


def last_check(repo_dir: Path, prefix: str) -> dict:
    """What `check` recorded for the part the last time, or {}."""
    path = repo_dir / prefix / CHECKED
    if path.is_symlink() or not path.is_file():
        return {}
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return {}
    if not isinstance(found, dict):
        return {}
    added = found.get("added")
    return found | {"added": [a for a in added if isinstance(a, str)] if isinstance(added, list) else []}


def failed_checks(repo: dict, repo_dir: Path, profile: dict, packs: dict) -> list[dict]:
    """The checked parts whose last `check` failed, as notice items."""
    out = []
    for pack, prefix in packs_of(repo, profile, packs):
        result = last_check(repo_dir, prefix)
        if failed := result.get("failed"):
            # the record sits in the repo, where anyone can write it, and this goes into the README: only a command the
            # pack has, and the error cleaned again
            known = {shlex.join(argv) for argv in pack["commands"].values()}
            failed = failed if isinstance(failed, str) and failed in known else "stackpack.py check"
            error = _last_line(result["error"]) if isinstance(result.get("error"), str) else "no reason recorded"
            item = {"prefix": prefix, "pack": pack["id"], "missing": [], "project": pack.project}
            out.append(item | {"failed": failed, "error": error})
    return out


def not_added(repo: dict, repo_dir: Path, profile: dict) -> list[dict]:
    """The additions to this repo's apps (server-rendered pages, PWA) that no `check --added` recorded, as notice items."""
    return [
        {"prefix": prefix, "pack": None, "missing": [], "adds": name}
        for name, prefix in additions_of(repo, profile)
        if name not in last_check(repo_dir, prefix).get("added", [])
    ]


def _last_line(text: str) -> str:
    """The last line a failed command printed, fit for a README: no colour codes, no home folder, no Markdown."""
    lines = [line.strip() for line in re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text).splitlines() if line.strip()]
    line = (lines[-1] if lines else "it printed nothing").replace(str(Path.home()), "~")
    return re.sub(r"[`<>\x00-\x1f]", "", line)[:200]


def _repo_pins(repo_dir: Path) -> dict[str, str]:
    """The [tools] of the repo's mise.toml: what `make` and CI use. {} when it has none that can be read."""
    try:
        tools = tomllib.loads((repo_dir / "mise.toml").read_text(encoding="utf-8")).get("tools")
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in tools.items() if isinstance(v, str)} if isinstance(tools, dict) else {}


def _tools(pack: dict, pins: dict | None = None) -> dict[str, str]:
    """A mise pack's tools, at the versions the repo pins (another app can raise one), else the pack's."""
    return {t: (pins or {}).get(t, v) for t, v in (pack["toolchain"].get("tools") or {}).items()}


def _in_tools(pack: dict, argv: list[str], pins: dict | None = None) -> list[str]:
    """The command with the pack's own tools on PATH: a mise pack's come from `mise exec`."""
    tools = _tools(pack, pins)
    return ["mise", "exec", *(f"{t}@{v}" for t, v in tools.items()), "--", *argv] if tools else argv


def install_tools(pack: dict, pins: dict | None = None) -> list[str] | None:
    """The command that installs a mise pack's tools, run before its generator and its checks; None for other packs.
    `mise exec erlang@x elixir@y -- ...` cannot install them: Elixir's install runs `elixir`, which needs Erlang's
    `erl` on PATH, and exec does not put it there. One `mise install` of all of them installs Erlang first (#164)."""
    tools = _tools(pack, pins)
    return ["mise", "install", *(f"{t}@{v}" for t, v in tools.items())] if tools else None


def _launch(argv: list[str], folder: Path, env: dict, log) -> subprocess.Popen:
    """Start one of the part's commands in its folder, in its own process group, with all it prints going to `log`."""
    return subprocess.Popen(argv, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)


def _port_in_use(port: int) -> bool:
    """Something answers on the port, on either loopback address: a dev server may listen on only one of them."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        with contextlib.suppress(OSError), socket.socket(family) as s:
            if s.connect_ex((host, port)) == 0:
                return True
    return False


def _starts(pack: dict, folder: Path, env: dict, pins: dict) -> str | None:
    """Start the app and wait for its health check; what went wrong, or None. Always stops what it started."""
    health = pack["health"]
    url = f"http://localhost:{health['port']}{health['path']}"
    if _port_in_use(health["port"]):
        return f"port {health['port']} is already in use, so the app was not started"
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # a proxy cannot reach this machine's app
    with tempfile.TemporaryFile() as log:
        proc = _launch(_in_tools(pack, pack["commands"]["dev"], pins), folder, env, log)
        try:
            end = time.monotonic() + START_TIMEOUT
            while time.monotonic() < end and proc.poll() is None:
                with contextlib.suppress(OSError, http.client.HTTPException):  # an HTTP error status is an OSError too
                    with direct.open(url, timeout=5) as answer:
                        if answer.status == 200:
                            return None
                time.sleep(1)
        finally:
            ended = proc.poll()
            _kill(proc)
        log.seek(0)
        said = _last_line(log.read().decode("utf-8", "replace"))
        return f"it stopped: {said}" if ended is not None else f"{url} did not answer in {START_TIMEOUT} seconds: {said}"


def passed_before(repo_dir: Path, prefix: str) -> bool:
    last = last_check(repo_dir, prefix)
    return bool(last.get("passed")) and not last.get("failed")


def check_commands(pack: dict, pins: dict | None = None) -> list[list[str]]:
    """Every command `check` runs for the part, in order, with the tool versions the repo pins; `dev` is stopped once
    the health check answers."""
    names = [*CHECKS, *(["dev"] if pack.get("health") else [])]
    first = [install] if (install := install_tools(pack, pins)) else []
    return first + [_in_tools(pack, pack["commands"][n], pins) for n in names if pack["commands"].get(n)]


def created(repo_dir: Path, prefix: str, pack: dict) -> bool:
    """Whether Buildstrata made the app of this part: its generator ran, or its template was written. An app a person
    made, and a part that was declined or failed, is never checked."""
    kind = pack["create"]["kind"]
    if kind == "generator":
        return (repo_dir / prefix / MARKER).is_file()
    return kind == "none" or not holds_back(repo_dir, prefix, pack)


def check_part(pack: dict, repo_dir: Path, prefix: str, added: list[str]) -> dict:
    """Run the part's checks in order, up to the first that fails, and record the result."""
    folder, pins = repo_dir / prefix, _repo_pins(repo_dir)
    env = {**os.environ, "MISE_TRUSTED_CONFIG_PATHS": str(repo_dir.resolve()), "CI": "true"}
    result = {"prefix": prefix, "pack": pack["id"], "passed": [], "failed": None, "error": None}
    # `format` rewrites files: only while the app is being made, never on a tested starter or an app people work on
    fresh = pack.project and not passed_before(repo_dir, prefix)
    install = install_tools(pack, pins)
    # (name, the command as reported, the command as run): the install step is reported as itself
    steps = [("tools", install, install)] if install else []
    steps += [
        (n, pack["commands"][n], _in_tools(pack, pack["commands"][n], pins))
        for n in CHECKS
        if pack["commands"].get(n) and (n != "format" or fresh)
    ]
    for name, argv, command in steps:
        with tempfile.TemporaryFile() as log:
            try:
                proc = _launch(command, folder, env, log)
            except OSError as e:
                result.update(failed=shlex.join(argv), error=_last_line(str(e)))
                break
            try:
                proc.wait(timeout=TIMEOUT)
                why = None
            except subprocess.TimeoutExpired:
                why = f"it did not finish within {TIMEOUT} seconds"
            finally:
                _kill(proc)
            log.seek(0)
            said = log.read().decode("utf-8", "replace")
        if why or proc.returncode:
            print(said[-4000:], file=sys.stderr)
            result.update(failed=shlex.join(argv), error=why or _last_line(said))
            break
        result["passed"].append(name)
    else:
        if pack.get("health") and pack["commands"].get("dev"):
            if why := _starts(pack, folder, env, pins):
                result.update(failed=shlex.join(pack["commands"]["dev"]), error=why)
            else:
                result["passed"].append("start")
    for rel in drop_same_copies(folder):  # `format` can make a copy the same as its file (#165)
        print(f"{prefix}{rel}: the same as its file, removed", file=sys.stderr)
    # an addition counts as made only once the app passes with it
    added = sorted({*last_check(repo_dir, prefix).get("added", []), *([] if result["failed"] else added)})
    kept = {"added": added} if added else {}
    kept |= {"date": datetime.date.today().isoformat(), **{k: result[k] for k in ("passed", "failed", "error")}}
    _write(folder / CHECKED, json.dumps(kept, indent=2) + "\n", 0o644)
    return result


def check_repo(profile: dict, packs: dict, out: Path, name: str, added: list[str] | None = None) -> int:
    repo = next((r for r in profile["repos"] if r["name"] == name), None)
    if repo is None or not (out / repo["path"] / MANIFEST).is_file():
        raise GenerateError(f"--repo {name}: not in the profile, or not generated yet")
    repo_dir = out / repo["path"]
    added, hosts = added or [], dict(additions_of(repo, profile))
    if wrong := [a for a in added if a not in hosts]:
        raise GenerateError(f"--added {', '.join(wrong)}: the answers add nothing like that to {name}")
    into = {hosts[a] for a in added}
    wanted = [(pack, prefix) for pack, prefix in packs_of(repo, profile, packs) if pack.project or prefix in into]
    made = [(pack, prefix) for pack, prefix in wanted if created(repo_dir, prefix, pack)]
    if gone := into - {prefix for _, prefix in made}:
        raise GenerateError(f"--added: {name}/{min(gone)} has no app that Buildstrata created to add to")
    if problems := preflight(out, repo_dir, [prefix + CHECKED for _, prefix in made]):
        raise GenerateError(problems)
    parts = [check_part(pack, repo_dir, prefix, [a for a in added if hosts[a] == prefix]) for pack, prefix in made]
    notice(profile, packs, out, only=name)
    skipped = [prefix for pack, prefix in wanted if (pack, prefix) not in made]  # not created by us: nothing ran there
    print(json.dumps({"repo": name, "parts": parts, "skipped": skipped}, indent=2))
    if not parts:
        print(f"stackpack.py: nothing was checked in {name}", file=sys.stderr)
        return NOTHING_CHECKED
    return 1 if any(p["failed"] for p in parts) else 0


# ---- run --------------------------------------------------------------------------------------------------


def _kill(proc: subprocess.Popen) -> None:
    """Kill the command and what it started: npx, uvx and pnpm leave the work to child processes."""
    if hasattr(os, "killpg"):  # POSIX: the command leads its own process group
        with contextlib.suppress(ProcessLookupError, PermissionError):  # nothing left in it
            os.killpg(proc.pid, signal.SIGKILL)
    proc.kill()
    proc.wait()


def execute(argv: list[str], cwd: Path) -> None:
    shown = shlex.join(argv)
    try:
        # the generator's own output goes to stderr: stdout is our JSON
        proc = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=sys.stderr, start_new_session=True)
    except OSError as e:
        raise GeneratorFailed(f"`{shown}` could not start: {e}") from e
    try:
        proc.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise GeneratorFailed(f"`{shown}` did not finish within {TIMEOUT} seconds") from e
    finally:
        # however it ended (timeout, Ctrl-C, SIGTERM, SIGHUP, any exit code): nothing it started may write after this
        _kill(proc)
    if proc.returncode != 0:
        raise GeneratorFailed(f"`{shown}` failed with exit code {proc.returncode}")


def apply_edits(project: Path, edits: list[dict]) -> None:
    """Make the pack's `create.edits` in the generated project. Each `find` must be there: when a new generator
    version changed the file, the part fails rather than going ahead without the setting."""
    root = project.resolve()
    for e in edits:
        path = project / e["file"]
        # never through a link (the file or a folder above it): the generator made them, and the copy drops them
        if not path.is_file() or path.resolve() != root / e["file"]:
            raise GeneratorFailed(f"create.edits: the generator wrote no file {e['file']}")
        text = path.read_bytes().decode("utf-8")
        if e["find"] not in text:
            raise GeneratorFailed(f"create.edits: {e['file']} has no {e['find']!r}; the generator changed it, so the pack needs updating")
        path.write_bytes(text.replace(e["find"], e["replace"]).encode("utf-8"))


def _folder_dropped(parts: list[str], pattern: str) -> bool:
    """True when the folder `parts`, or one above it, is what the `x/**` pattern names."""
    folder = pattern[: -len("/**")]
    n = folder.count("/") + 1
    return any(fnmatchcase("/".join(parts[i : i + n]), folder) for i in range(len(parts) - n + 1))


def dropped_by(rel: str, patterns: list[str]) -> bool:
    """True when the file `rel` is not to be copied: the built-in list, then the pack's `patterns`."""
    parts = rel.split("/")
    folded = [p.casefold() for p in parts]  # claude.md is CLAUDE.md on a case-insensitive disk
    if folded[-1] in NAME_DROP or any(_folder_dropped(folded[:-1], p) for p in FOLDER_DROP):
        return True
    for pattern in patterns:
        if pattern.endswith("/**"):  # that folder, at any depth
            if _folder_dropped(parts[:-1], pattern):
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


def _create(path: Path, data, mode: int, made: list[Path]) -> None:
    """`_write`, noting in `made` the folders and the file it adds, so that `_undo` can take them back."""
    missing = []
    for parent in path.parents:
        if parent.exists():
            break
        missing.append(parent)
    made += reversed(missing)
    _write(path, data, mode)
    made.append(path)


def _undo(made: list[Path]) -> None:
    for path in reversed(made):
        with contextlib.suppress(OSError):  # a folder that someone else put a file in stays
            path.rmdir() if path.is_dir() else path.unlink()


def copy_project(project: Path, dest: Path, drop: list[str], made: list[Path]) -> tuple[list[str], list[str]]:
    """Copy what the generator made into `dest` without overwriting anything. Returns (copied, dropped) relpaths;
    a folder dropped whole is listed once, ending in `/`."""
    copied, dropped = [], []
    folder_drops = [p for p in drop if p.endswith("/**")]
    for folder, dirs, files in os.walk(project):  # never follows a symlinked folder
        here = Path(folder)
        for d in list(dirs):
            rel = (here / d).relative_to(project).as_posix()
            parts = rel.split("/")
            if (
                d.rstrip(" .").casefold() in UNSAFE_PARTS  # a generator must never reach the repo's git hooks
                or any(_folder_dropped([p.casefold() for p in parts], p) for p in FOLDER_DROP)
                or any(_folder_dropped(parts, p) for p in folder_drops)
            ):
                dirs.remove(d)
                dropped.append(rel + "/")
            elif (here / d).is_symlink():
                dirs.remove(d)
                dropped.append(rel)
        for name in files:
            src = here / name
            rel = src.relative_to(project).as_posix()
            if src.is_symlink() or not src.is_file() or name.casefold() in UNSAFE_PARTS or dropped_by(rel, drop) or _blocked(dest, rel):
                dropped.append(rel)
                continue
            data = src.read_bytes()
            executable = data.startswith(b"#!") or src.stat().st_mode & 0o111
            _create(dest / rel, data, 0o755 if executable else 0o644, made)
            copied.append(rel)
    return sorted(copied), sorted(dropped)


def seed_project(pack: dict, project: Path) -> None:
    """Copy `create.seed` (paths in the pack's files/) into the generated project before `create.after` runs, for
    settings those commands must see: the Nuxt pack's pnpm overrides, which the lockfile records (#101)."""
    seed = pack["create"].get("seed", [])
    if not seed:
        return
    files = Path(pack.folder) / "files"
    for rel in seed:
        src, dst = files / rel, project / rel
        if src.is_symlink() or not src.is_file():
            raise GeneratorFailed(f"create.seed: {rel} is not a file in {files}")
        if any(p.is_symlink() for p in (dst, *dst.parents) if p.is_relative_to(project)):
            raise GeneratorFailed(f"create.seed: {rel} would be written through a link")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)


def run_part(repo: dict, dest: Path, prefix: str, pack: dict, answers: dict | None = None, pins: dict | None = None) -> dict:
    """Generate one part and write its marker. On any failure the repo is left as it was. `pins`: the repo's mise.toml
    tools, so a mise pack's tools are installed at the versions the repo uses."""
    name = project_name(repo, prefix)
    run, after = commands_of(pack, name, answers)
    install = install_tools(pack, pins)
    tmp = Path(tempfile.mkdtemp())
    project = tmp / name

    def check_project():
        if project.is_symlink() or not project.is_dir():
            raise GeneratorFailed(f"`{shlex.join(run[-1])}` left no real folder named {name}")

    try:
        cwd = tmp
        if pack["create"].get("cwd") == "project":  # the generator writes into the folder it is in
            project.mkdir()
            cwd = project
        for argv in ([install] if install else []) + run:
            execute(argv, cwd)
        check_project()
        seed_project(pack, project)
        for argv in after:
            execute(argv, project)
        check_project()  # an `after` command could have swapped it for a link
        apply_edits(project, chosen_edits(pack, answers or {}))
        made: list[Path] = []
        try:
            copied, dropped = copy_project(project, dest, pack["create"].get("drop", []), made)
            marker = {"format": MARKER_FORMAT, "pack": pack["id"], "run": run, "after": after, "copied": copied, "dropped": dropped}
            marker["date"] = datetime.date.today().isoformat()
            _create(dest / MARKER, json.dumps(marker, indent=2) + "\n", 0o644, made)
        except BaseException as e:
            _undo(made)
            if isinstance(e, Exception):
                raise GeneratorFailed(f"copying into the repo failed, nothing was kept: {e}") from e
            raise
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return marker


def _served(repo: dict, profile: dict, packs: dict, out: Path) -> list[tuple[dict, str]]:
    """The repo's parts that have a pack. Refuses a marker that cannot be trusted (a symlink, a folder in the way),
    so that `plan` and `run` agree on what is done."""
    served = packs_of(repo, profile, packs)
    if problems := preflight(out, out / repo["path"], [prefix + MARKER for _, prefix in served]):
        raise GenerateError(problems)
    return served


def run_repo(profile: dict, packs: dict, out: Path, name: str) -> int:
    repo = next((r for r in profile["repos"] if r["name"] == name), None)
    if repo is None:
        raise GenerateError(f"--repo {name}: not in the profile; it lists " + ", ".join(r["name"] for r in profile["repos"]))
    repo_dir = out / repo["path"]
    if not (repo_dir / MANIFEST).is_file():
        raise GenerateError(f"{repo_dir}: not generated yet; run generate.py first")
    served = [(pack, prefix) for pack, prefix in _served(repo, profile, packs, out) if pack["create"]["kind"] == "generator"]
    unmarked = [(pack, prefix) for pack, prefix in served if not (repo_dir / prefix / MARKER).is_file()]
    pending = [(pack, prefix) for pack, prefix in unmarked if not app_file(repo_dir / prefix, written(repo_dir, prefix), pack)]
    if served and not pending:
        there = [prefix + app_file(repo_dir / prefix, written(repo_dir, prefix), pack) for pack, prefix in unmarked]
        why = f"the app is already there ({', '.join(there)})" if there else f"already generated ({MARKER} is there)"
        print(f"{name}: {why}", file=sys.stderr)
        return 3
    # every part is checked before the first one runs. A part whose toolchain is missing is skipped and named, so
    # one old program does not hold back the other apps; only when no part can run is the whole repo refused.
    missing = {prefix: toolchain_problems(pack) for pack, prefix in pending}
    runnable = [(pack, prefix) for pack, prefix in pending if not missing[prefix]]
    if pending and not runnable:
        raise GenerateError([f"{pack['id']}: {p}" for pack, prefix in pending for p in missing[prefix]])
    skipped = [{"prefix": prefix, "pack": pack["id"], "missing": missing[prefix]} for pack, prefix in pending if missing[prefix]]
    for item in skipped:
        print(f"{name}: {item['prefix']} skipped, its toolchain is missing: {'; '.join(item['missing'])}", file=sys.stderr)
    parts, status = [], 0
    for pack, prefix in runnable:
        try:
            marker = run_part(repo, repo_dir / prefix, prefix, pack, confirmed_answers(profile), _repo_pins(repo_dir))
            parts.append({"prefix": prefix, **marker})
        except (GeneratorFailed, GenerateError, OSError, ValueError) as e:
            print(f"{name}: {pack['id']}: {e}", file=sys.stderr)
            status = 1
            break
    if status == 0:  # a failed run leaves the repo as it was; `notice`, run after the last repo, names that app
        notice(profile, packs, out, only=name)
    print(json.dumps({"repo": name, "parts": parts, "skipped": skipped}, indent=2))  # ASCII: no locale can fail it
    return status


def main(argv=None) -> int:
    _see_installed_programs()
    ap = argparse.ArgumentParser(description="Run a stack pack's project generator, after consent")
    sub = ap.add_subparsers(dest="action", required=True)
    for action in ("plan", "run", "check", "notice"):
        cmd = sub.add_parser(action)
        cmd.add_argument("--profile", required=True, help="the workspace's project-profile.yaml")
        cmd.add_argument("--out", required=True, help="the folder generate.py wrote the repos into")
        cmd.add_argument("--root", default=str(DEFAULT_ROOT), help="plugin root (data/, defaults/, stack-packs/)")
        if action == "plan":
            cmd.add_argument("--draft", action="store_true", help="accept a ready draft: a preview before approval")
        if action in ("run", "check"):
            cmd.add_argument("--repo", required=True, help="the repo's name in the profile")
            cmd.add_argument("--yes", action="store_true", help="the person has seen the commands and agreed")
        if action == "check":
            cmd.add_argument("--added", action="append", default=[], choices=list(ADDITIONS), help="what was just added to an app")
    args = ap.parse_args(argv)
    if argv is None:  # as a script: end on SIGTERM or SIGHUP through the clean-up, not past it
        for sig in (getattr(signal, n) for n in ("SIGTERM", "SIGHUP") if hasattr(signal, n)):
            if signal.getsignal(sig) != signal.SIG_IGN:  # under nohup a hangup stays ignored
                signal.signal(sig, lambda signum, _frame: sys.exit(128 + signum))
    if args.action in ("run", "check") and not args.yes:
        print(f"{args.action} needs --yes: show the commands from `plan` and ask the person first", file=sys.stderr)
        return 2
    try:
        profile, packs = load(Path(args.profile), Path(args.root), draft_ok=getattr(args, "draft", False))
        out = Path(args.out)
        if args.action == "run":
            return run_repo(profile, packs, out, args.repo)
        if args.action == "check":
            return check_repo(profile, packs, out, args.repo, args.added)
        if args.action == "notice":
            print(json.dumps(notice(profile, packs, out), ensure_ascii=False, indent=2))
            return 0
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
