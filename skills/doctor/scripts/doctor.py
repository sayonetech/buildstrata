#!/usr/bin/env python3
"""Check that this machine is ready for Buildstrata, and say how to fix what is not (ADR 0013).

Reads the install plan (skills/install/install-set.json, generated from defaults/plugins.yaml) through the
installer's own code, so the two never disagree about what should be there. Each line is OK, Needs fixing (with a
fix) or Could not check (with why); something that cannot be verified is never shown as OK.

  doctor.py [--profile project-profile.yaml | --answers-file FILE | --answers JSON] [--include IDS] [--no-mcp] [--json]
            [--exit-zero]

Without --profile or answers it uses project-profile.yaml from the current folder when there is one.

It installs, configures and signs in to nothing, and refreshes no marketplace. It runs only read commands:
`claude plugin list --json`, `claude plugin marketplace list --json`, `claude mcp list`, each CLI's `check`, each
sign-in `check` from the plan, `git` reads without optional locks, `--version` and `--help`. Two of them can touch
caches: `claude mcp list` starts each server to health-check it (an `npx`/`uvx` server may download its package;
--no-mcp skips it), and a cloud sign-in check may refresh that tool's cached credentials. Standard library only.

Exit codes: 0 nothing needs fixing, 1 something does (0 with --exit-zero), 2 cannot run (no `claude`, unreadable plan,
bad arguments).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

sys.dont_write_bytecode = True  # importing the installer must not write __pycache__ into the plugin folder
HERE = Path(__file__).resolve().parent
PLUGIN = HERE.parents[2]
sys.path.append(str(PLUGIN / "skills" / "install" / "scripts"))
import install  # noqa: E402  (the installer's plan selection and detection)

OK, FIX, UNKNOWN = "OK", "Needs fixing", "Could not check"
PROFILE = "project-profile.yaml"  # used from the current folder when no --profile or answers are given
NEEDED_FOR = ("setup", "make lint", "make coverage", "containers")  # the `for` values data/repo-tools.yaml uses
PLAIN_VERSION = re.compile(r"[0-9]+(\.[0-9]+){0,3}")  # a floor read from a repo is used only when it is this
# A plugin's extra connector that waits for a sign-in on first use: not a problem, but worth a line (#50).
OPTIONAL = "Optional"
# A program the project needs (Docker, uv, Node.js...): Buildstrata itself works without it, the project does not.
WARN = "Warning"
TIMEOUT = 90  # a sign-in check may call its service; never cut one short (gh warns against it)
STATUS_MARK = re.compile(r" - (?=[✔✓!✘✗⏸⊘])")  # `name: target - <status>`; the status starts with its symbol


def run(cmd: list[str], timeout: int = TIMEOUT, cwd: Path | None = None) -> subprocess.CompletedProcess | None:
    """Run a read-only command without a shell; None when it could not run or did not finish."""
    exe = shutil.which(cmd[0])  # also finds Windows .cmd shims
    if not exe:
        return None
    try:
        return subprocess.run(
            [exe, *cmd[1:]],
            capture_output=True,
            text=True,
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            env=install.CHILD_ENV,
            cwd=cwd,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def version_of(text: str) -> tuple[int, ...] | None:
    found = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return tuple(int(g) for g in found.groups() if g is not None) if found else None


def parse_min(text: str) -> tuple[int, ...]:
    return tuple(int(x) for x in str(text).split("."))


def fits(have: tuple[int, ...], floors: list[tuple[int, ...]]) -> bool:
    """The packs' rule (stackpack.py): at least a floor of the same major version, or a newer major than all."""
    return any(have[0] == f[0] and not older(have, f) for f in floors) or have[0] > max(f[0] for f in floors)


def older(a: tuple[int, ...], b: tuple[int, ...]) -> bool:
    """a < b, with the shorter padded with zeros, so 2.57 equals 2.57.0."""
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) < b + (0,) * (n - len(b))


def redact(text: str) -> str:
    """Drop user:password@ from URLs, so a token in a remote is never printed."""
    return re.sub(r"(//)[^/@\s]+@", r"\1", text or "")


# How to fix a plugin whose hooks call a program that is missing, where the generic fix would mislead (#74).
MISSING_HOOK_FIX = {
    "claude-mem": "run its own installer (the command is in /buildstrata:install's Optional steps), or turn it off:"
    " claude plugin disable {pid}",
}


SHELL_BUILTINS = {"cd", "source", "exec", "test", "export", "set", "unset", "eval", "true", "false", "command", "builtin"}
SHELL_BUILTINS |= {"if", "for", "while", "until", "case", "then", "do", "type", "read", "trap", "umask", "ulimit", "alias"}


def hook_programs(root: Path) -> set[str]:
    """The programs a plugin's hooks start: the bare first word of each command hook in hooks/hooks.json."""
    try:
        data = json.loads((root / "hooks" / "hooks.json").read_text())
    except (OSError, ValueError):
        return set()
    events = data.get("hooks", data) if isinstance(data, dict) else {}
    found = set()
    for groups in events.values() if isinstance(events, dict) else []:
        for group in groups if isinstance(groups, list) else []:
            for hook in (group.get("hooks") or []) if isinstance(group, dict) else []:
                if not isinstance(hook, dict) or hook.get("type", "command") != "command":
                    continue
                command = str(hook.get("command") or "")
                try:
                    first = command if hook.get("args") is not None else (shlex.split(command) or [""])[0]
                except ValueError:
                    continue
                # no path, no variable, and no shell builtin (`cd dir && ...` is not a program on PATH)
                if first and first not in SHELL_BUILTINS and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+-]*", first):
                    found.add(first)
    return found


def install_hint(tool: str) -> str:
    macos = install.os_key() == "macos"
    if tool == "pyyaml":
        if macos and sys.executable.startswith(("/opt/homebrew", "/usr/local")):
            return "brew install pyyaml"
        if not macos:
            return "sudo apt install python3-yaml (Debian/Ubuntu), or: python3 -m pip install pyyaml"
        return "python3 -m pip install pyyaml   (or run the skills' scripts with `uv run --with pyyaml`)"
    brew = {"python": "brew install python@3.13", "git": "brew install git", "gh": "brew install gh", "node": "brew install node"}
    if macos and tool in brew:
        return brew[tool]
    return {
        "python": "install Python 3.11 or later from your package manager or python.org",
        "git": "install git from your package manager (for example `sudo apt install git`)",
        "gh": "install the GitHub CLI: https://github.com/cli/cli#installation",
        "node": "install Node.js 22 or later (an LTS line): https://nodejs.org",
        "java": "install a JDK, version 25 or later (for example from https://adoptium.net)",
        "claude": "claude update",
    }.get(tool, f"install {tool}")


class Doctor:
    def __init__(self, plan: dict, include: set[int], answers: dict, check_mcp: bool, targets=None, profile=None, workspace=None):
        self.plan, self.check_mcp = plan, check_mcp
        self.profile = profile  # the parsed project-profile.yaml, when one was read: the programs its repos will need
        self.workspace = workspace  # the profile's folder: stack-packs/ in it holds the packs made for this project
        self.targets = targets or []  # (repo folder, parts it holds, label): the generated repos the profile reaches
        self.lines: list[dict] = []
        self.too_old: set[str] = set()
        self.synced: dict[str, dict] = {}  # plugin name -> its row, for plugins synced from a claude.ai account
        self.details = self.plugin_details()  # one `claude plugin list`, shared with the installer
        self.inst = install.Installer(
            plan, include, dry_run=True, answers=answers, plugins=set(self.details or {})
        )  # reads; installs nothing
        self.inst.synced = set(self.synced)  # a synced plugin counts as installed for the plan's settings too (#76)
        self.items = self.inst.selected()
        self.project_items = [item for item, _ in self.inst.selected_project()]  # installed per repo (ADR 0014)

    def add(self, check: str, status: str, detail: str = "", fix: str = "") -> None:
        line = {"check": check, "status": status}
        if detail:
            line["detail"] = detail
        if fix:
            line["fix"] = fix
        self.lines.append(line)

    # ---- prerequisites -------------------------------------------------------------------------------------

    def tool_version(self, tool: str, cmd: list[str], have_text: str | None = None) -> None:
        req = (self.plan.get("requirements") or {}).get(tool, {})
        if have_text is None:
            if not shutil.which(cmd[0]):
                return self.add(tool, FIX, f"`{cmd[0]}` is not installed", install_hint(tool))
            p = run(cmd, timeout=30)
            have_text = (p.stdout or p.stderr) if p else ""
        have = version_of(have_text)
        if have is None:
            return self.add(tool, UNKNOWN, f"could not read its version from `{' '.join(cmd)}`")
        shown = ".".join(map(str, have))
        if req.get("min") and older(have, parse_min(req["min"])):
            self.too_old.add(tool)
            why = f" ({req['why']})" if req.get("why") else ""
            return self.add(tool, FIX, f"version {shown}; Buildstrata needs {req['min']} or later{why}", install_hint(tool))
        self.add(tool, OK, f"version {shown}")

    def needs(self, tool: str) -> bool:
        """Whether a selected item needs this tool (for requirements marked when_needed)."""
        runners = {"node": ("npx", "node", "npm"), "gh": ("gh",)}.get(tool, (tool,))
        if any(tool in (item.get("needs") or []) for item in self.items + self.project_items):
            return True
        for item in self.items + self.project_items:
            cli = item.get("cli") or {}
            if self.inst.part_on(cli):
                words = [str(cli.get(k, "")).split()[:1] for k in ("check", install.os_key())]
                if any(w and w[0] in runners for w in words):
                    return True
            for s in item.get("signin") or []:
                if self.inst.part_on(s) and str(s.get("check", "")).split()[:1] in ([r] for r in runners):
                    return True
            servers = item.get("mcp") or []
            for m in servers if isinstance(servers, list) else [servers]:
                if self.inst.part_on(m) and m.get("command") in runners:
                    return True
        return False

    def prerequisites(self) -> None:
        self.tool_version("claude", ["claude", "--version"])
        self.tool_version("python", [sys.executable], have_text=".".join(map(str, sys.version_info[:3])))
        p = run([sys.executable, "-I", "-c", "import yaml"], timeout=30)
        if p is None:
            self.add("PyYAML", UNKNOWN, "could not run Python to check")
        elif p.returncode == 0:
            self.add("PyYAML", OK, "importable with `python3 -I`, as the skills run it")
        else:
            self.add("PyYAML", FIX, "not importable with `python3 -I` (the bootstrap and estimate skills need it)", install_hint("pyyaml"))
        self.tool_version("git", ["git", "--version"])
        for tool, cmd in (("gh", ["gh", "--version"]), ("node", ["node", "--version"]), ("java", ["java", "--version"])):
            req = (self.plan.get("requirements") or {}).get(tool)
            if req is None and tool == "java":  # checked only when the plan sets a floor for it
                continue
            if (req or {}).get("when_needed") and not self.needs(tool):
                continue
            if tool == "java" and shutil.which("java"):  # `openjdk 25 2025-09-16`: the major version may stand alone
                p = run(cmd, timeout=30)
                first = ((p.stdout or p.stderr) if p else "").strip().splitlines()[:1]
                m = re.search(r"\s(\d+)(?:\.(\d+))?(?:\.(\d+))?\b", first[0]) if first else None
                self.tool_version(tool, cmd, have_text=".".join(g or "0" for g in m.groups()) if m else "")
            else:
                self.tool_version(tool, cmd)

    # ---- plugins -------------------------------------------------------------------------------------------

    def plugin_details(self) -> dict[str, dict] | None:
        """Installed user plugins by id; None when `claude plugin list --json` did not answer."""
        p = run(["claude", "plugin", "list", "--json"], timeout=60)
        if p is None or p.returncode != 0:
            return None
        try:
            # one malformed row is skipped, not the whole list (review of #77)
            data = json.loads(p.stdout or "[]")
            if not isinstance(data, list):  # an error object, say: not an answer (review of #77)
                return None
            rows = [r for r in data if isinstance(r, dict) and isinstance(r.get("id"), str)]
            # synced from the person's claude.ai account and turned on: the plugin loads already (#76)
            self.synced = {
                r["id"].split("@")[0]: r
                for r in rows
                if r.get("scope") == "synced" and (r.get("enabled") is not False or r.get("requiredByOrganization"))
            }
            return {r["id"]: r for r in rows if r.get("scope", "user") == "user"}
        except (ValueError, KeyError, TypeError, AttributeError):
            return None

    def marketplace_copy(self, name: str) -> tuple[dict, str]:
        """(plugin name -> listed version, last refresh) from the local marketplace copy; ({}, '') when unreadable.
        This layout is not a stated stable format (ADR 0013), so anything unexpected means 'Could not check'."""
        try:
            known = json.loads((Path.home() / ".claude" / "plugins" / "known_marketplaces.json").read_text())
            entry = known[name]
            data = json.loads((Path(entry["installLocation"]) / ".claude-plugin" / "marketplace.json").read_text())
            listed = {x["name"]: x.get("version") for x in data.get("plugins", []) if isinstance(x, dict) and x.get("name")}
            return listed, str(entry.get("lastUpdated", ""))[:10]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            return {}, ""

    def selected_plugins(self):
        for item in self.items:
            groups = item.get("plugins") or []
            if groups and isinstance(groups[0], str):
                groups = [{"marketplace": item["marketplace"], "plugins": groups}]
            for g in groups:
                if self.inst.part_on(g):
                    for name in g["plugins"]:
                        yield name, g["marketplace"]

    def plugins(self) -> None:
        seen = set()
        copies: dict[str, tuple[dict, str]] = {}
        for name, mp in self.selected_plugins():
            key = f"{name}@{mp['name']}"
            if key in seen:
                continue
            seen.add(key)
            if self.details is None:
                self.add(key, UNKNOWN, "`claude plugin list --json` did not answer")
                continue
            d = self.details.get(key)
            wrong = self.inst.wrong_marketplace(mp)
            if d is None and name in self.synced:  # loads already, whatever the marketplace (ADR 0020, review of #77)
                # from the account's copy: printable characters only, and short (review of #77)
                v = re.sub(r"[^\x20-\x7e]", "", str(self.synced[name].get("version") or "unknown"))[:40] or "unknown"
                self.add(key, OK, f"synced from your Claude account (matched by name), version {v}")
            elif wrong:
                self.add(
                    key,
                    FIX,
                    redact(wrong),
                    f"claude plugin marketplace remove {mp['name']} (this also removes its plugins), then /buildstrata:install",
                )
            elif d is None:
                self.add(key, FIX, "not installed for this user", "/buildstrata:install")
            elif mp["name"] not in self.inst.marketplaces:
                self.add(key, UNKNOWN, f"installed, but where the marketplace '{mp['name']}' comes from could not be read")
            elif d.get("errors"):
                self.add(key, FIX, redact("; ".join(map(str, d["errors"])))[:300], "/buildstrata:install")
            elif d.get("enabled") is False:
                self.add(key, FIX, "installed but turned off", f"claude plugin enable {key}")
            else:
                if mp["name"] not in copies:
                    copies[mp["name"]] = self.marketplace_copy(mp["name"])
                listed, when = copies[mp["name"]]
                have, latest = str(d.get("version", "")), listed.get(name)
                lv, hv = version_of(str(latest or "")), version_of(have)
                newer = bool(lv and hv and older(hv, lv))
                if newer:  # only a strictly newer listed version: the copy may be stale, or use another scheme
                    self.add(
                        key,
                        FIX,
                        f"version {have}; the marketplace lists {latest} (as of {when or 'its last refresh'})",
                        "/buildstrata:install",
                    )
                    continue
                self.add(key, OK, f"installed, version {have or 'unknown'}")
                self.add(
                    f"{key} is current",
                    UNKNOWN,
                    "no newer version is known here without refreshing the marketplace" + (f" (last refreshed {when})" if when else ""),
                )

    def project_plugins(self) -> None:
        """Each generated repo's project-only plugins (ADR 0014): `claude plugin list --json` run inside the repo shows
        them with scope local and the repo as their project path. Skills and MCP servers of these items are not checked
        per repo yet; their language servers are, as machine programs (clis)."""
        lists: dict[Path, list | None] = {}
        unchecked: list[str] = []  # items, or parts of them, no repo line covers: never left out silently
        for item, parts in self.inst.selected_project():
            ids = self.inst.plugin_ids(item, only_on=True)
            held_by_one = any(held & parts for _, held, _ in self.targets)
            if not held_by_one:
                unchecked.append(f"{item['name']} (no generated repo holds {', '.join(sorted(parts))})")
            elif any(item.get(k) for k in ("skills", "mcp")):
                unchecked.append(f"{item['name']} (its skills or MCP server)")
            for folder, held, label in self.targets:
                if not ids or not (held & parts):
                    continue
                if folder not in lists:
                    p = run(["claude", "plugin", "list", "--json"], timeout=60, cwd=folder)
                    try:
                        lists[folder] = json.loads(p.stdout or "[]") if p is not None and p.returncode == 0 else None
                    except ValueError:
                        lists[folder] = None
                rows = lists[folder]
                for pid in ids:
                    check = f"{pid} [{label}]"
                    if rows is None:
                        self.add(check, UNKNOWN, f"`claude plugin list --json` did not answer in {label}")
                        continue
                    row = next(
                        (
                            r
                            for r in rows
                            if isinstance(r, dict)
                            and r.get("id") == pid
                            and r.get("scope") == "local"
                            and install.same_dir(r.get("projectPath") or "", folder)
                        ),
                        None,
                    )
                    # the label is a path from the profile, and the fix is pasted into a shell; no `cd` when run
                    # inside the repo itself (#60)
                    cd = "" if install.same_dir(folder, Path.cwd()) else f"cd {shlex.quote(label)} && "
                    fix = f"{cd}make setup"
                    if row is None:
                        self.add(check, FIX, f"not installed in {label} (project-only)", fix)
                    elif row.get("errors"):
                        self.add(check, FIX, redact("; ".join(map(str, row["errors"])))[:300], fix)
                    elif row.get("enabled") is False:
                        self.add(
                            check,
                            FIX,
                            f"installed in {label} but turned off",
                            f"{cd}claude plugin enable {shlex.quote(pid)} --scope local",
                        )
                    else:
                        self.add(check, OK, f"installed in {label}, version {row.get('version') or 'unknown'}")
        if unchecked:
            self.add(
                "project-only items",
                UNKNOWN,
                "not checked in the repos: " + "; ".join(unchecked),
                "run `make setup` in each repo to install or update them there",
            )

    def project_tools(self) -> None:
        """The programs each generated repo needs (its .buildstrata/tools.json, the same list `make setup` checks
        first, #48), with their versions against the pack's floor (#56). Each tool once, naming the repos.

        A repo is not trusted: from its tools.json only tool ids and floors (plain version numbers) are read. What runs,
        and the install text, come from this plugin's own data/repo-tools.yaml."""
        try:
            import yaml

            known = yaml.safe_load((PLUGIN / "data" / "repo-tools.yaml").read_text(encoding="utf-8"))["tools"]
        except (ImportError, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
            self.add("tools", UNKNOWN, f"could not read Buildstrata's list of tools ({type(e).__name__}); not checked")
            return
        wanted: dict[tuple, tuple[dict, list[str], list[str]]] = {}
        for folder, _, label in self.targets:
            try:
                tools = json.loads((folder / ".buildstrata" / "tools.json").read_text())["tools"]
            except (OSError, ValueError, KeyError, TypeError):
                self.add(
                    f"tools [{label}]",
                    UNKNOWN,
                    "no readable .buildstrata/tools.json (generated before Buildstrata wrote it)",
                    "run bootstrap's generate again to write it",
                )
                continue
            for t in tools if isinstance(tools, list) else []:
                tool_id = t.get("id") if isinstance(t, dict) else None
                spec = known.get(tool_id) if isinstance(tool_id, str) else None
                floor = t.get("floor") if isinstance(t, dict) else None
                if spec is None or not (isinstance(floor, list) and all(isinstance(f, str) and PLAIN_VERSION.fullmatch(f) for f in floor)):
                    self.add(
                        f"tools [{label}] entry {len(self.lines)}",  # one line each, never the repo's own text
                        UNKNOWN,
                        "an entry Buildstrata does not know in its tools.json; not run",
                    )
                    continue
                key = (tool_id, tuple(floor))
                needed_for = t.get("for") if t.get("for") in NEEDED_FOR else "setup"  # never the repo's free text
                wanted.setdefault(key, (spec, [], [needed_for]))[1].append(label)
        # From an empty folder: in a repo, a go.mod `toolchain` line or a package.json `packageManager` could make
        # the version check download and run another toolchain.
        with tempfile.TemporaryDirectory() as neutral:
            for (_, floor), (spec, labels, needed_for) in wanted.items():
                self.tool_line(spec, floor, labels, needed_for[0], Path(neutral))

    def planned_tools(self) -> None:
        """Before any repo is generated: the programs the profile's repos will need, worked out the way bootstrap's
        generate writes each repo's tools.json (their stack packs' toolchains, plus Docker and Lefthook when the answers
        call for them). Missing ones are warnings: Buildstrata works without them, the project will not run."""
        try:
            sys.path.insert(0, str(PLUGIN / "skills" / "bootstrap" / "scripts"))
            import generate  # noqa: E402  (needs PyYAML, like the profile itself)
            import repo_tools  # noqa: E402

            packs = generate.load_stack_packs(PLUGIN, self.workspace)
            wanted: dict[tuple, tuple[dict, list[str]]] = {}
            for repo in self.profile.get("repos") or []:
                if not isinstance(repo, dict) or not repo.get("kind"):
                    continue
                label = str(repo.get("path") or repo.get("name") or repo["kind"])
                values = generate.tool_answers(repo, self.profile, PLUGIN, packs)  # as generate works them out
                for t in repo_tools.tools_for(generate.packs_of(repo, self.profile, packs), values):
                    wanted.setdefault((t["id"], tuple(t["floor"])), (t, []))[1].append(label)
        except Exception as e:  # noqa: BLE001  (a profile mid-way through the questionnaire may not resolve yet)
            self.add("tools", UNKNOWN, f"could not work out the programs the project needs ({type(e).__name__}); not checked")
            return
        with tempfile.TemporaryDirectory() as neutral:
            for (_, floor), (t, labels) in wanted.items():
                self.tool_line(t, floor, labels, t["for"], Path(neutral))

    def tool_line(self, spec: dict, floor: tuple, labels: list[str], needed_for: str, cwd: Path) -> None:
        """One `tool:` line: installed, and at the version the repos need."""
        check = f"tool: {spec['name']}"
        where = f"{', '.join(labels)} ({needed_for})"
        version = " or ".join(floor)
        fix = spec["install"].replace("{version}", version) if version else spec["install"].replace(" {version}", "")
        p = run([str(a) for a in spec["check"]], timeout=60, cwd=cwd)
        if p is None:
            self.add(check, WARN, f"not installed; {where} needs it", fix)
            return
        have = version_of((p.stdout or "") + "\n" + (p.stderr or ""))
        floor_is = spec.get("floor_is")
        if not floor or floor_is:
            self.add(check, OK, "installed" + (f"; it installs {floor_is} {version} or later" if floor_is and floor else ""))
        elif have is None:
            self.add(check, UNKNOWN, f"installed, but `{' '.join(spec['check'])}` printed no version; {where} needs {version}")
        elif fits(have, [parse_min(f) for f in floor]):
            self.add(check, OK, "version " + ".".join(map(str, have)))
        else:
            self.add(check, WARN, f"version {'.'.join(map(str, have))}; {where} needs {version} or later", fix)
            return
        if spec["check"][:1] == ["docker"]:
            self.docker_running(where)

    def docker_running(self, where: str) -> None:
        """Docker installed is not enough: Compose needs its engine running (`docker info` asks the engine)."""
        p = run(["docker", "info", "--format", "{{.ServerVersion}}"], timeout=30)
        if p is None or p.returncode != 0:
            self.add(
                "tool: Docker engine",
                WARN,
                f"Docker is installed but its engine is not running; {where} needs it",
                "start Docker Desktop (Linux: `sudo systemctl start docker`)",
            )
        else:
            self.add("tool: Docker engine", OK, "running")

    # ---- MCP servers ---------------------------------------------------------------------------------------

    def mcp_status(self) -> dict[str, str] | None:
        """Server name -> its status text; None when `claude mcp list` did not answer."""
        # From the home folder: in a project folder the list also holds that project's own .mcp.json servers,
        # and one with the same name as a plan server would pass for the user-level one.
        p = run(["claude", "mcp", "list"], timeout=180, cwd=Path.home())
        if p is None:
            return None
        out = {}
        for line in p.stdout.splitlines():
            parts = STATUS_MARK.split(line, maxsplit=1)
            if len(parts) == 2 and ": " in parts[0]:
                out[parts[0].split(": ", 1)[0].strip()] = parts[1].strip()
        # its exit code is not documented: trust the status lines it printed, and fail only when there are none
        return out if out or p.returncode == 0 else None

    def judge_mcp(self, name: str, status: str | None, where: str) -> None:
        key = f"mcp:{name}"
        if status is None:
            if where == "plan":
                return self.add(key, FIX, "not configured for this user", "/buildstrata:install")
            # a connector the plugin lists that Claude Code does not offer here (for example one that needs a claude.ai
            # account): not something Buildstrata relies on, so not a problem (#73)
            return self.add(
                key,
                OPTIONAL,
                "a connector its plugin lists, which Claude Code does not show here",
                "if you want it, run /mcp in Claude Code to see whether it is offered",
            )
        s = status.lower()
        if status.startswith(("✔", "✓")) and "connected" in s:
            self.add(key, OK, "connected")
        elif "needs authentication" in s and where == "plugin":
            self.add(
                key,
                OPTIONAL,
                "a connector its plugin brings; sign in when you first use it",
                f"run /mcp in Claude Code, select {name} and sign in",
            )
        elif "needs authentication" in s:
            self.add(key, FIX, "needs you to sign in", f"run /mcp in Claude Code, select {name} and sign in")
        elif "dynamic client registration" in s and where == "plugin":
            # /buildstrata:install cannot change this, so pointing there sent people round in a loop (#50)
            self.add(
                key,
                OPTIONAL,
                "a connector its plugin brings; its sign-in server does not work with Claude Code's /mcp sign-in"
                " (no dynamic client registration), so it needs its own setup",
                "see the plugin's documentation for this connector, or leave it unused",
            )
        elif status.startswith(("✘", "✗")):
            self.add(
                key,
                FIX,
                redact(status.lstrip("✘✗ ").strip())[:300],
                f"run /mcp in Claude Code and look at {name}; then /buildstrata:install",
            )
        elif "blocked" in s:
            self.add(
                key,
                FIX,
                status.lstrip("⏸⊘✘✗ ").strip()[:200],
                "your organization's managed settings block it; ask whoever manages Claude Code for you",
            )
        elif "not checked" in s:
            self.add(key, UNKNOWN, "not health-checked here (Claude Code starts stdio servers only in a folder you trust)")
        elif "pending approval" in s:
            self.add(key, FIX, status.lstrip("⏸⊘ ").strip()[:200], f"run /mcp in Claude Code and approve {name}")
        elif "disabled" in s:
            if where == "plan":  # the plan relies on it
                self.add(key, FIX, "turned off, and Buildstrata's plan uses it", f"run /mcp in Claude Code and turn {name} on")
            else:  # a plugin's extra server that someone may have turned off on purpose
                self.add(key, UNKNOWN, "turned off (maybe on purpose)", f"if you use it, run /mcp in Claude Code and turn {name} on")
        else:
            self.add(key, UNKNOWN, f"status not recognised: {redact(status)[:120]}")

    def mcp(self) -> None:
        wanted = []
        for item in self.items:
            servers = item.get("mcp") or []
            for m in servers if isinstance(servers, list) else [servers]:
                if self.inst.part_on(m) and m.get("name") not in wanted:
                    wanted.append(m["name"])
        from_plugins = []  # servers the selected, installed plugins bring: plugin:<namespace>:<server>
        for name, mp in self.selected_plugins():
            d = (self.details or {}).get(f"{name}@{mp['name']}") or self.synced.get(name)
            if d and d.get("enabled") is not False and isinstance(d.get("mcpServers"), dict):
                ns = d.get("mcpServerNamespace") or name
                from_plugins += [f"plugin:{ns}:{server}" for server in d["mcpServers"] if f"plugin:{ns}:{server}" not in from_plugins]
        if not self.check_mcp:
            if wanted or from_plugins:
                self.add("MCP servers", UNKNOWN, f"{len(wanted) + len(from_plugins)} not checked (--no-mcp)")
            return
        status = self.mcp_status()
        if status is None:
            if wanted or from_plugins:
                self.add("MCP servers", UNKNOWN, "`claude mcp list` did not answer")
            return
        for name in wanted:
            self.judge_mcp(name, status.get(name), "plan")
        for name in from_plugins:
            server = name.rsplit(":", 1)[-1]
            if name not in status and any(k != name and k in status and k.rsplit(":", 1)[-1] == server for k in from_plugins):
                continue  # Claude Code lists a server two plugins bring once, under the other plugin (#50)
            self.judge_mcp(name, status.get(name), "plugin")

    # ---- CLIs, skills, settings, sign-ins ------------------------------------------------------------------

    def clis(self) -> None:
        """CLI parts are programs on the machine, so a project-only item's (a language server) is checked here too."""
        seen = set()
        project_ids = {id(item) for item in self.project_items}
        for item in self.items + self.project_items:
            c = item.get("cli")
            if not c or not self.inst.part_on(c):
                continue
            key = f"cli:{item['name']}"
            check = c.get("check")
            if not check:
                self.add(key, UNKNOWN, "the plan gives no check command")
                continue
            if check in seen:
                continue
            seen.add(check)
            if not c.get(install.os_key()):
                fix = f"install it by hand: {item.get('upstream', 'see its docs')}"
            elif id(item) in project_ids:
                fix = "run `make setup` in a generated repo (or /buildstrata:install from the workspace)"
            else:
                fix = "/buildstrata:install"
            if not shutil.which(shlex.split(check)[0]):
                self.add(key, FIX, f"`{shlex.split(check)[0]}` is not installed", fix)
                continue
            p = run(shlex.split(check), timeout=60)
            if p is None:
                self.add(key, UNKNOWN, f"`{check}` did not finish")
            elif p.returncode == 0:
                status = install.pin_status(c, (p.stdout or "") + (p.stderr or ""))
                if status is False:
                    self.add(key, FIX, f"older than the pinned {c['version']}", fix)
                elif status is None:
                    self.add(key, UNKNOWN, f"`{check}` works but shows no version to compare with the pinned {c['version']}")
                else:
                    shown = install.version_tuple((p.stdout or "") + (p.stderr or ""))
                    self.add(key, OK, f"`{check}` works" + (f", version {'.'.join(map(str, shown))}" if shown else ""))
            else:
                self.add(key, FIX, f"`{check}` failed", fix)

    def skills(self) -> None:
        for item in self.items:
            s = item.get("skills")
            if not s:
                continue
            checkout, dest_root, _ = install.skill_paths(s)
            names = [Path(rel).name for rel in s["paths"]]
            key = f"skills:{','.join(names)}"
            missing = [n for n in names if not (dest_root / n / "SKILL.md").exists()]
            if missing:
                self.add(key, FIX, f"not linked into {dest_root}: {', '.join(missing)}", "/buildstrata:install")
                continue
            ours = all((dest_root / Path(rel).name).resolve() == (checkout / rel).resolve() for rel in s["paths"])
            if not ours or not (checkout / ".git").exists():
                self.add(key, UNKNOWN, "linked from your own copy, not the pinned checkout; its version is yours to manage")
                continue
            git = ["git", "--no-optional-locks", "-C", str(checkout)]  # reads must not rewrite .git/index
            head = run([*git, "rev-parse", "HEAD"], timeout=30)
            dirty = run([*git, "status", "--porcelain"], timeout=30)
            if head is None or head.returncode != 0 or dirty is None or dirty.returncode != 0:
                self.add(key, UNKNOWN, f"could not read the state of {checkout}")
            elif dirty.stdout.strip():
                self.add(
                    key, FIX, f"{checkout} has local changes", f"remove {checkout} (or move your edits out), then /buildstrata:install"
                )
            elif head.stdout.strip() != s.get("ref"):
                self.add(key, FIX, f"at {head.stdout.strip()[:12]}, but the plan pins {str(s.get('ref'))[:12]}", "/buildstrata:install")
            else:
                self.add(key, OK, f"at the pinned commit {s['ref'][:12]}")

    def settings(self) -> None:
        for item in self.items:
            for entry in item.get("settings") or []:
                path = Path(entry["path"]).expanduser()
                key = f"settings:{entry['path']}"
                by_hand = f"set {json.dumps(entry['json'])} in {path} yourself"
                if path.is_symlink():
                    self.add(key, UNKNOWN, f"{path} is a link; the installer leaves it alone", by_hand)
                    continue
                try:
                    current = json.loads(path.read_text()) if path.exists() else {}
                except (OSError, ValueError):
                    self.add(key, UNKNOWN, f"cannot read {path} as JSON", by_hand)
                    continue
                if not isinstance(current, dict):
                    self.add(key, FIX, f"{path} is not a JSON object", by_hand)
                elif all(k in current and type(current[k]) is type(v) and current[k] == v for k, v in entry["json"].items()):
                    self.add(key, OK, "set")
                else:
                    self.add(key, FIX, f"{json.dumps(entry['json'])} is not set", "/buildstrata:install")

    def signins(self) -> None:
        seen = set()
        for item in self.items:
            for s in item.get("signin") or []:
                if not self.inst.part_on(s):
                    continue
                if s.get("unverifiable"):
                    key = f"sign-in: {item['name']}"
                    if key not in seen:
                        seen.add(key)
                        self.add(key, UNKNOWN, s["unverifiable"], s.get("fix", ""))
                    continue
                if s["check"] in seen:
                    continue
                seen.add(s["check"])
                cmd = shlex.split(s["check"])
                key = f"sign-in: {cmd[0]}"
                if not shutil.which(cmd[0]):
                    self.add(key, UNKNOWN, f"`{cmd[0]}` is not installed, so its sign-in cannot be checked")
                    continue
                if cmd[0] in self.too_old:
                    self.add(key, UNKNOWN, f"`{cmd[0]}` is older than Buildstrata needs; update it first")
                    continue
                if s.get("if_supported"):
                    first_flag = next((i for i, w in enumerate(cmd) if w.startswith("-")), len(cmd))
                    helptext = run([*cmd[:first_flag], "--help"], timeout=30)  # the command's words, no flag values
                    if helptext is None or helptext.returncode != 0:
                        self.add(key, UNKNOWN, f"could not read `{' '.join(cmd[:first_flag])} --help`, so the check was not run")
                        continue
                    if s["if_supported"] in (helptext.stdout + helptext.stderr):
                        cmd.append(s["if_supported"])
                p = run(cmd)  # output discarded: it may name accounts or tokens
                if p is None:
                    self.add(key, UNKNOWN, f"`{s['check']}` did not finish")
                elif p.returncode != 0:
                    self.add(key, FIX, f"`{s['check']}` says you are not signed in (or you are offline)", s["fix"])
                elif s.get("verifies") is False:
                    self.add(key, UNKNOWN, s.get("note") or "a saved account exists, but its sign-in is not verified", s["fix"])
                else:
                    self.add(key, OK, s.get("note") or "signed in")

    def hooks(self) -> None:
        """Every enabled user plugin, in the plan or not: the programs its hooks run must be on PATH, or each of them
        fails on every tool call (#74). Only a hook's first word is looked up; a hook that starts from a variable or a
        path is left to Claude Code."""
        loaded = dict(self.details or {})
        user_names = {pid.split("@")[0] for pid, d in loaded.items() if d.get("enabled") is not False}
        # a synced copy loads only when no marketplace copy of the same name does (Claude Code's name-conflict rule)
        loaded |= {r["id"]: r for name, r in self.synced.items() if name not in user_names}
        for pid, d in sorted(loaded.items()):
            if d.get("enabled") is False or not d.get("installPath"):
                continue
            missing = sorted({cmd for cmd in hook_programs(Path(d["installPath"])) if not shutil.which(cmd)})
            if missing:
                names = ", ".join(f"`{m}`" for m in missing)
                self.add(
                    f"hooks: {pid}",
                    FIX,
                    f"its hooks run {names}, which is not on PATH, so they fail on every tool call",
                    MISSING_HOOK_FIX.get(pid.split("@")[0], "install {names}, or turn the plugin off: claude plugin disable {pid}").format(
                        names=names, pid=pid
                    ),
                )

    def manual(self) -> None:
        for item in self.items:
            if item.get("kind") == "manual":
                steps = [
                    st if isinstance(st, str) else st["step"]
                    for st in item.get("after_install") or []
                    if isinstance(st, str) or self.inst.part_on(st)
                ]
                if item.get("optional"):  # its first step is how to get it; /buildstrata:install lists the rest
                    more = (
                        f" (then {len(steps) - 1} more step{'s' * (len(steps) > 2)} that /buildstrata:install lists)"
                        if len(steps) > 1
                        else ""
                    )
                    first = re.sub(r"^Optional[,:]?\s*", "", steps[0]) if steps else ""
                    first = re.sub(rf"^{re.escape(short(item['name']))}(\s*\([^)]*\))?:\s*", "", first)  # its name is already shown
                    # `detail` stays the same for every optional item: --json consumers may match it (review of #77)
                    self.add(item["name"], OPTIONAL, "set up by hand, only if you want it", first + more)
                else:
                    self.add(item["name"], UNKNOWN, "set up by hand; doctor cannot see it", "; ".join(steps)[:400])

    def run(self) -> list[dict]:
        if install.os_key() == "windows":
            self.add("Windows", UNKNOWN, "doctor is not tested on Windows yet (ADR 0013); some lines may be wrong")
        self.prerequisites()
        if self.targets:
            self.project_tools()
        elif self.profile:
            self.planned_tools()
        if self.project_items and self.targets:
            self.project_plugins()
        elif self.project_items:
            self.add(
                "project-only items",
                UNKNOWN,
                f"{len(self.project_items)} language or framework items install into each generated repo, not user-wide;"
                " no generated repo was found from here, so doctor checked the user-level set and their language servers"
                " (machine programs), not the repos",
                "run doctor from the project folder (with --profile project-profile.yaml) once the repos exist,"
                " or `make setup` in a repo to install them there",
            )
        self.plugins()
        self.mcp()
        self.clis()
        self.skills()
        self.settings()
        self.signins()
        self.hooks()
        self.manual()
        return self.lines


def version_of_buildstrata() -> str:
    try:
        return json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text()).get("version", "unknown")
    except (OSError, ValueError, AttributeError):
        return "unknown"


PREREQUISITES = ("claude", "python", "PyYAML", "git", "gh", "node", "java", "Windows")
AREAS = (  # (area, does this check belong to it); the first match wins, in this order
    ("Tools", lambda c: c in PREREQUISITES),
    ("Repo tools", lambda c: c.startswith(("tool:", "tools"))),
    ("CLIs", lambda c: c.startswith("cli:")),
    ("Plugins", lambda c: "@" in c or c.startswith("hooks:")),
    ("Skills", lambda c: c.startswith("skills:")),
    ("MCP servers", lambda c: c.startswith(("mcp:", "MCP servers"))),
    ("Sign-ins", lambda c: c.startswith("sign-in:")),
    ("Settings", lambda c: c.startswith("settings:")),
)
MARK = {OK: "✅", FIX: "❌", WARN: "🟠", OPTIONAL: "🟡", UNKNOWN: "⚪"}  # all two cells wide, so the columns stay aligned
COLOUR = {OK: "32", FIX: "31", WARN: "38;5;208", OPTIONAL: "33", UNKNOWN: "2", "fix": "36;1"}  # green, red, orange, yellow, dim, bold cyan
WIDTH, LABEL = 100, 12  # report width, and the scoreboard's area column


def area_of(check: str) -> str:
    return next((name for name, belongs in AREAS if belongs(check)), "Other")


DONE_WORD = {"Plugins": "installed", "Skills": "linked", "MCP servers": "connected", "Sign-ins": "signed in", "Settings": "set"}
METER = 20  # cells in the readiness meter


def units(x: dict) -> list[str]:
    """The things one line stands for: a skills line can cover several skills."""
    if x["check"].startswith("skills:"):
        return x["check"].removeprefix("skills:").split(",")
    return [short(x["check"])]


def label_of(check: str) -> str:
    """The name to show for a line: a phrase ("whether 12 plugins are the newest") stays as it is."""
    return check if check.startswith("whether ") or check in ("MCP servers", "project-only items", "repos") else short(check)


def short(check: str) -> str:
    """A name a person recognises: superpowers@claude-plugins-official -> superpowers, mcp:plugin:a:b -> b."""
    check = re.sub(r"^(skills|cli|tool|sign-in|hooks|settings):\s*", "", check)
    if check.startswith("mcp:"):
        check = check.rsplit(":", 1)[-1]
    return re.sub(r"\s*\(.*\)$", "", check).split("@")[0]


def ok_summary(area: str, rows: list[dict]) -> str:
    """What sits after the count of an area that passed."""
    if area == "Tools":
        return ", ".join(
            f"{x['check']} {x['detail'].removeprefix('version ')}" if x.get("detail", "").startswith("version") else x["check"]
            for x in rows
        )
    if area == "Skills":
        return "at their pinned commits"
    if area in ("Repo tools", "CLIs"):
        return ", ".join(short(x["check"]) for x in rows)
    synced = sum(1 for x in rows if x.get("detail", "").startswith("synced from your Claude account"))
    return f"{synced} synced from your Claude account" if synced else ""


def problem_text(area: str, fixes: list[dict]) -> str:
    """What sits after the count of an area with problems: the problem itself when there is one, a short phrase when
    they are all the same kind, and otherwise a pointer to the details below."""
    if len(fixes) == 1 and len(units(fixes[0])) == 1:
        return f"{short(fixes[0]['check'])}: {fixes[0].get('detail', '')}"
    if all(x.get("detail", "").startswith("not ") for x in fixes):
        n = sum(len(units(x)) for x in fixes)
        return f"{n} not {DONE_WORD.get(area, 'in place')} yet"
    return f"{len(fixes)} to fix, see below"


def grouped(rows: list[dict]) -> list[str]:
    """Detail lines: items whose detail reads the same are named together, so twelve "not installed" become one line."""
    groups: dict[str, list[str]] = {}
    for x in rows:
        names = units(x)
        detail = x.get("detail", "")
        tail = ": " + ", ".join(n.strip() for n in names)
        key = detail[: -len(tail)] if detail.endswith(tail) else detail  # "not linked into ~/.claude/skills: grill-me"
        groups.setdefault(key, []).extend(names)
    return [f"{key}: {', '.join(names)}" if key else ", ".join(names) for key, names in groups.items()]


def by_area(rows: list[dict]) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for x in rows:
        out.setdefault(area_of(x["check"]), []).append(x)
    return out


def cells(done: int, total: int, width: int = METER) -> int:
    """Filled cells: full only when everything is done, and none only when nothing is (review of #77: 59 of 60
    rounded to a full bar)."""
    if not total or done >= total:
        return width
    return min(width - 1, max(1 if done else 0, round(width * done / total)))


def meter(ok: int, total: int) -> tuple[str, str]:
    filled = cells(ok, total)
    return "▓" * filled, "░" * (METER - filled)


def render(lines: list[dict], profile: str | None, colour: bool = False) -> str:
    """The report (design B, chosen after the group 1 trial): the next step first, a readiness meter, one scoreboard
    row per area, then the details. Warnings, optional and unchecked items never count against the meter. Empty rows and
    sections are left out (#73)."""

    def paint(key: str, text: str) -> str:
        return f"\033[{COLOUR[key]}m{text}\033[0m" if colour and text else text

    def wrap(text: str, indent: str = "", first: str = "") -> list[str]:
        out = textwrap.wrap(
            text, WIDTH, initial_indent=first or indent, subsequent_indent=indent, break_on_hyphens=False, break_long_words=False
        )
        return out or [first or indent]

    current = [x for x in lines if x["status"] == UNKNOWN and x["check"].endswith(" is current")]
    unknown = [x for x in lines if x["status"] == UNKNOWN and x not in current]
    if current:
        names = ", ".join(short(x["check"].removesuffix(" is current")) for x in current)
        unknown.append({"check": f"whether {len(current)} plugins are the newest", "detail": f"{current[0]['detail']} ({names})"})
    fixes = [x for x in lines if x["status"] == FIX]
    optional = [x for x in lines if x["status"] == OPTIONAL]
    warns = [x for x in lines if x["status"] == WARN]
    oks = [x for x in lines if x["status"] == OK]

    out: list[str] = []
    # 1. the next step
    by_fix: dict[str, list[dict]] = {}
    for x in fixes:
        by_fix.setdefault(x.get("fix", ""), []).append(x)
    n_fix = sum(len(units(x)) for x in fixes)
    if not fixes:
        line = "Nothing to fix."
        if warns:
            n = sum(len(units(x)) for x in warns)
            line += f" {n} warning{'s' * (n != 1)}: the project needs program{'s' * (n != 1)} Buildstrata itself does not, see 🟠 below."
        if any(x not in current and not x["check"].startswith("whether ") for x in unknown):
            line += " Some things could not be checked: see ⚪ below."
        out += wrap(line)
    elif len(by_fix) == 1 and next(iter(by_fix)):
        fix = next(iter(by_fix))
        verb = "run " if fix.startswith(("/", "`")) or " " not in fix else ""
        text = f"Next step: {verb}{fix.rstrip('.')}. It fixes all {n_fix} problem{'s' * (n_fix != 1)} below."
        first, *rest = wrap(text)  # wrapped plain, painted after: colour codes must not count toward the width
        out += [first.replace("Next step:", paint("fix", "Next step:"), 1), *rest]
    else:
        out.append(paint("fix", "Next steps:"))
        for i, (fix, rows) in enumerate(sorted(by_fix.items(), key=lambda kv: (-len(kv[1]), kv[0] != "/buildstrata:install")), 1):
            n = sum(len(units(x)) for x in rows)
            what = fix or "see the details below"
            out += wrap(f"{what} (fixes {n})", "     ", f"  {i}. ")
    # 2. the meter: things in place out of things that should be
    done = sum(len(units(x)) for x in oks)
    total = done + n_fix
    if total:  # nothing checked (an empty run): no meter
        full, empty = meter(done, total)
        out += ["", f"Ready  {paint(OK, full)}{paint(UNKNOWN, empty)}  {done} of {total} checks"]
    out.append("")

    # 3. the scoreboard
    def row(label: str, status: str, count: str, text: str) -> list[str]:
        head = f"  {label.ljust(LABEL)}{MARK[status]}  {count.ljust(9)} "
        # the mark is one character but two cells wide, so the next lines start one character further in
        first, *rest = wrap(text, " " * (LABEL + 16), head) if text else [head.rstrip()]
        return [first.replace(count, paint(status, count), 1), *rest]

    for area in [a for a, _ in AREAS] + ["Other"]:
        good = [x for x in oks if area_of(x["check"]) == area]
        bad = [x for x in fixes if area_of(x["check"]) == area]
        warned = [x for x in warns if area_of(x["check"]) == area]
        if not good and not bad and not warned:
            continue
        have = sum(len(units(x)) for x in good)
        want = have + sum(len(units(x)) for x in bad + warned)
        count = f"{have} of {want}"
        if bad:
            out += row(area, FIX, count, problem_text(area, bad))
        elif warned:
            text = (
                f"{short(warned[0]['check'])}: {warned[0].get('detail', '')}"
                if len(warned) == 1
                else (f"{len(warned)} warnings ({', '.join(short(x['check']) for x in warned)}), see below")
            )
            out += row(area, WARN, count, text)
        else:
            out += row(area, OK, count, ok_summary(area, good))
    if optional:
        out += row("Optional", OPTIONAL, str(len(optional)), ", ".join(label_of(x["check"]) for x in optional))
    if unknown:
        out += row("Not checked", UNKNOWN, str(len(unknown)), ", ".join(label_of(x["check"]) for x in unknown))
    # 4. the details, quieter
    details: list[str] = []
    if any(len(rows) > 1 or len(units(rows[0])) > 1 for rows in by_area(fixes).values()):
        details.append("To fix")
        # every problem, also one its scoreboard row already names: the header points here for all of them (#98)
        for area in [a for a, _ in AREAS] + ["Other"]:
            bad = [x for x in fixes if area_of(x["check"]) == area]
            for text in grouped(bad):
                details += wrap(f"{area}, {text}", "    ", "  ")
    for title, rows in (
        ("Warnings (the project needs these; Buildstrata does not)", warns),
        ("Optional", optional),
        ("Not checked", unknown),
    ):
        if rows:
            details.append(title)
            for x in rows:
                how = f" How: {x['fix']}" if x.get("fix") else ""
                detail = x.get("detail", "").rstrip(".")
                details += wrap(f"{label_of(x['check'])}: {detail}.{how}", "    ", "  ")
    if details:
        out += [""] + [paint(UNKNOWN, d) if colour else d for d in details]
    where = f"with {profile}" if profile else "for the core set (no project-profile.yaml in this folder)"
    where = {"answers": "with the answers passed in"}.get(profile or "", where)
    if profile and profile.startswith("core:"):
        where = f"for the core set (reading {profile[5:]} needs PyYAML)"
    out += ["", paint(UNKNOWN, f"Checked by Buildstrata {version_of_buildstrata()} {where}.")]
    return "\n".join(out)


def print_human(lines: list[dict], profile: str | None = None) -> None:
    colour = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    print(render(lines, profile, colour))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plan", type=Path, default=install.DEFAULT_PLAN)
    ap.add_argument("--include", default="", help="comma-separated item ids, as for the installer")
    ap.add_argument("--profile", type=Path, help="project-profile.yaml: also check the items its answers call for (needs PyYAML)")
    ap.add_argument("--answers-file", type=Path, help="a JSON file holding the profile's answers (instead of --profile)")
    ap.add_argument("--answers", help="the profile's answers as JSON (instead of --profile)")
    ap.add_argument("--no-mcp", action="store_true", help="skip `claude mcp list`, which health-checks every server")
    ap.add_argument("--json", action="store_true", help="print the checks as one JSON line")
    ap.add_argument(
        "--exit-zero",
        action="store_true",
        help="exit 0 even when something needs fixing (the report says so); for the skill, where exit 1 shows as a failed call",
    )
    a = ap.parse_args(argv)
    if not (a.profile or a.answers or a.answers_file) and Path(PROFILE).is_file():
        a.profile = Path(PROFILE)  # the folder's own profile, so nobody has to look for it first (#73)
    if not shutil.which("claude"):
        print("Claude Code's `claude` command is not on PATH. Install Claude Code first: https://code.claude.com", file=sys.stderr)
        return 2
    try:
        plan = json.loads(a.plan.read_text())
        include = {int(x) for x in a.include.split(",") if x.strip()}
        answers = json.loads(a.answers_file.read_text() if a.answers_file else (a.answers or "{}"))
        if not isinstance(answers, dict) or not isinstance(plan, dict):
            raise ValueError("--answers must be a JSON object of question ids")
    except (OSError, ValueError) as e:
        print(f"Cannot read the install plan, --include or --answers: {e}", file=sys.stderr)
        return 2
    extra = []
    if a.profile:
        try:
            import yaml
        except ImportError:
            yaml = None
            extra.append(
                {
                    "check": "project extras",
                    "status": UNKNOWN,
                    "detail": "reading --profile needs PyYAML; only the core set was checked",
                    "fix": "install PyYAML, or pass the profile's answers with --answers-file <json file>",
                }
            )
        if yaml is not None:
            try:
                answers = (yaml.safe_load(a.profile.read_text()) or {}).get("answers") or {}
            except (OSError, yaml.YAMLError, AttributeError) as e:
                print(f"Cannot read {a.profile}: {e}", file=sys.stderr)
                return 2
    targets, profile = [], {}
    if a.profile and answers:
        try:
            profile = (yaml.safe_load(a.profile.read_text()) or {}) if yaml is not None else {}
            targets, rejected = install.repo_targets(a.profile, profile, answers)
            for _, reason in rejected:
                extra.append({"check": "repos", "status": UNKNOWN, "detail": reason})
        except (OSError, ValueError, AttributeError) as e:
            extra.append({"check": "repos", "status": UNKNOWN, "detail": f"could not read the repos from {a.profile}: {e}"})
    try:
        workspace = a.profile.resolve().parent if a.profile else None
        doctor = Doctor(plan, include, answers, check_mcp=not a.no_mcp, targets=targets, profile=profile or None, workspace=workspace)
        lines = doctor.run() + extra
    except (subprocess.SubprocessError, OSError, KeyError, TypeError, AttributeError, ValueError) as e:
        print(f"doctor could not finish: {type(e).__name__}: {e}", file=sys.stderr)
        return 2
    if a.profile and yaml is None:
        profile_name = f"core:{a.profile}"  # the profile could not be read: say so in the header, not "with the profile"
    elif a.profile:
        profile_name = str(a.profile)
    else:
        profile_name = "answers" if (a.answers or a.answers_file) else None
    if a.json:
        print(json.dumps({"buildstrata": version_of_buildstrata(), "profile": str(a.profile) if a.profile else None, "checks": lines}))
    else:
        print_human(lines, profile_name)
    return 1 if any(x["status"] == FIX for x in lines) and not a.exit_zero else 0


if __name__ == "__main__":
    sys.exit(main())
