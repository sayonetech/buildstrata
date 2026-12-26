#!/usr/bin/env python3
"""Install Buildstrata's install set for the current user, without questions.

Reads the install plan (install-set.json, generated from defaults/plugins.yaml), installs every
"always" item, every item whose `when` the project's answers meet (--profile or --answers), and
the ids passed with --include. What is already there is brought up to date instead: marketplaces are
refreshed and installed plugins updated (`claude plugin update`), skill checkouts pulled. MCP servers
and CLIs that exist are left as they are. It carries on
past failures and ends with one report: installed, skipped, failed, and the steps only a person
can do (sign-ins, browser extensions, admin passwords).

Uses only the Python standard library and Claude Code's own CLI:
  claude plugin marketplace add <source> --scope user
  claude plugin install <plugin>@<marketplace> --scope user
  claude mcp add --scope user ...

Exit codes: 0 all good, 1 something failed (see report), 2 cannot run (no `claude`, bad plan).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

DEFAULT_PLAN = Path(__file__).resolve().parent.parent / "install-set.json"
TIMEOUT = 600


# Child commands must never wait for a person: no stdin, and git must fail instead of asking for a password.
CHILD_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}


def run(cmd: list[str] | str, shell: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, shell=shell, capture_output=True, text=True, timeout=TIMEOUT, stdin=subprocess.DEVNULL, env=CHILD_ENV)


def progress(state: str, key: str, detail: str = "") -> None:
    """One line per step on stderr, so a long run shows it is moving; the report stays on stdout."""
    print(f"{state}: {key}" + (f" ({detail})" if detail else ""), file=sys.stderr, flush=True)


def answer_values(answers: dict, qid: str) -> list[str]:
    """The answer to one question as a list of lower-case strings ([] when unanswered)."""
    a = answers.get(qid)
    if isinstance(a, dict):
        a = [a.get("value"), a.get("other")] if a.get("value") == "Other" else a.get("value")
    values = a if isinstance(a, list) else [a]
    return [str(v).strip().lower() for v in values if v not in (None, "")]


def meets(when: str, answers: dict) -> bool:
    """`QID = value`, `QID != value` or `QID includes value`, joined by ` or `. An answer matches a value
    it starts with, so option text with a bracketed example still matches. Unanswered never matches."""
    for clause in when.split(" or "):
        m = re.fullmatch(r"\s*([A-Z]+\d+)\s*(!=|=|includes)\s*(.+?)\s*", clause)
        if not m:
            continue
        qid, op, want = m.group(1), m.group(2), m.group(3).lower()
        got = answer_values(answers, qid)
        hit = any(v.startswith(want) or (op == "includes" and want in v) for v in got)
        if (op == "!=" and got and not hit) or (op != "!=" and hit):
            return True
    return False


def claude(*args: str) -> subprocess.CompletedProcess:
    return run(["claude", *args])


def installed_plugins() -> set[str]:
    p = claude("plugin", "list", "--json")
    if p.returncode != 0:
        return set()
    try:
        return {x["id"] for x in json.loads(p.stdout or "[]") if x.get("scope", "user") == "user"}
    except (json.JSONDecodeError, KeyError, TypeError):
        return set()


def norm_source(src: str | None) -> str:
    """owner/repo, a GitHub URL or a path, compared case-insensitively without .git or a trailing slash."""
    s = (src or "").strip().lower().rstrip("/")
    s = re.sub(r"^(https?://|git@)github\.com[:/]", "", s)
    return s[:-4] if s.endswith(".git") else s


def known_marketplaces() -> dict[str, str]:
    """Marketplace name -> where it comes from, so a look-alike with the same name is never trusted."""
    p = claude("plugin", "marketplace", "list", "--json")
    try:
        rows = json.loads(p.stdout or "[]") if p.returncode == 0 else []
        return {x["name"]: norm_source(x.get("repo") or x.get("url") or x.get("path")) for x in rows}
    except (json.JSONDecodeError, KeyError, TypeError, AttributeError):
        return {}


def known_mcp_servers() -> set[str]:
    p = claude("mcp", "list")
    names = set()
    for line in (p.stdout or "").splitlines():
        if ": " in line:
            names.add(line.split(": ", 1)[0].strip())
    return names


def os_key() -> str:
    return {"Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")


def skill_paths(s: dict) -> tuple[Path, Path, str]:
    """(where the pinned repo is checked out, the folder skills are linked into, the checkout's folder name)."""
    dirname = re.sub(r"[^A-Za-z0-9._-]+", "__", s["repo"]).strip("_.")
    checkout = Path.home() / ".claude" / "buildstrata" / "skill-repos" / (dirname or "_")
    return checkout, Path.home() / ".claude" / "skills", dirname


def short(text: str) -> str:
    text = (text or "").strip().splitlines()
    return text[-1][:300] if text else ""


class Installer:
    def __init__(self, plan: dict, include: set[int], dry_run: bool, answers: dict | None = None, plugins: set[str] | None = None):
        self.plan, self.include, self.dry_run, self.answers = plan, include, dry_run, answers or {}
        self.report = {"installed": [], "updated": [], "skipped": [], "failed": [], "manual": [], "would_install": []}
        self.plugins = installed_plugins() if plugins is None else plugins
        self.marketplaces = known_marketplaces()
        self.seen: set[str] = set()
        self.refreshed: set[str] = set()  # marketplaces refreshed this run, each before its first plugin update
        self.mcp = None  # loaded lazily: `claude mcp list` health-checks every server

    def selected(self) -> list[dict]:
        out = []
        for item in self.plan["items"]:
            if item.get("kind") in ("none", "builtin", "ci", "ours"):
                continue
            when = item.get("when", "")
            if when == "always" or item.get("id") in self.include or (when != "never" and meets(when, self.answers)):
                out.append(item)
        return out

    def part_on(self, part: dict) -> bool:
        """A part of an item (a plugin group, MCP server or CLI) may carry its own `when`."""
        when = part.get("when") if isinstance(part, dict) else None
        return not when or when == "always" or meets(when, self.answers)

    def manual(self, step: str) -> None:
        if step not in self.report["manual"]:
            self.report["manual"].append(step)

    def done(self, key: str, ok: bool, detail: str = "") -> None:
        progress("installed" if ok else "FAILED", key, detail)
        if ok:
            self.report["installed"].append(key)
        else:
            self.report["failed"].append({"item": key, "error": detail})

    def step(self, key: str, already: bool, action, update=None) -> None:
        """Install `key` with `action`, or, when it is already there, bring it up to date with `update`."""
        if key in self.seen:  # two items can name the same plugin or server
            return
        self.seen.add(key)
        if already and (update is None or self.dry_run):
            progress("already there", key)
            self.report["skipped"].append(key)
        elif already:
            ok, detail = update()
            progress("updated" if ok else "update FAILED", key, "" if ok else detail)
            if ok:
                self.report["updated"].append(key)
            else:
                self.report["failed"].append({"item": key, "error": "update: " + detail})
        elif self.dry_run:
            progress("would install", key)
            self.report["would_install"].append(key)
        else:
            action()

    def install_plugin(self, item: dict) -> None:
        # `plugins` is a list of names from item["marketplace"], or a list of
        # {"marketplace": {...}, "plugins": [...]} groups when they come from several marketplaces.
        groups = item["plugins"]
        if groups and isinstance(groups[0], str):
            groups = [{"marketplace": item["marketplace"], "plugins": groups}]
        for group in groups:
            if self.part_on(group):
                self.install_plugin_group(group["marketplace"], group["plugins"])

    def has_a_plugin(self, item: dict) -> bool:
        """Whether any of the item's plugins is installed (an update that failed still counts as installed)."""
        groups = item["plugins"]
        if groups and isinstance(groups[0], str):
            groups = [{"marketplace": item["marketplace"], "plugins": groups}]
        return any(f"{n}@{g['marketplace']['name']}" in self.plugins for g in groups for n in g["plugins"])

    def wrong_marketplace(self, mp: dict) -> str:
        """Why a marketplace already on this machine under this name must not be used, or ''."""
        have = self.marketplaces.get(mp["name"])
        if have is None or have == norm_source(mp["source"]):
            return ""
        return (
            f"the marketplace '{mp['name']}' on this machine comes from {have or 'an unknown source'}, "
            f"not {mp['source']}; not installing from it. Check it with `claude plugin marketplace list`"
        )

    def install_plugin_group(self, mp: dict, names: list[str]) -> None:
        for name in names:
            key = f"{name}@{mp['name']}"
            wrong = self.wrong_marketplace(mp)
            if wrong:
                if key not in self.seen:
                    self.seen.add(key)
                    self.done(key, False, wrong)
                continue

            def act(name=name, key=key):
                if mp["name"] not in self.marketplaces:
                    p = claude("plugin", "marketplace", "add", mp["source"], "--scope", "user", "--json")
                    if p.returncode != 0:
                        return self.done(key, False, "marketplace add: " + short(p.stdout or p.stderr))
                    self.marketplaces[mp["name"]] = norm_source(mp["source"])
                p = claude("plugin", "install", key, "--scope", "user", "--json")
                self.done(key, p.returncode == 0, short(p.stdout or p.stderr))
                if p.returncode == 0:
                    self.plugins.add(key)

            def upd(key=key):
                if mp["name"] not in self.refreshed:  # only this verified marketplace, once a run
                    claude("plugin", "marketplace", "update", mp["name"])
                    self.refreshed.add(mp["name"])
                p = claude("plugin", "update", key, "--scope", "user", "--json")
                return p.returncode == 0, short(p.stdout or p.stderr)

            self.step(key, key in self.plugins, act, upd)

    def install_mcp(self, item: dict) -> None:
        servers = item["mcp"] if isinstance(item["mcp"], list) else [item["mcp"]]
        for m in servers:
            if self.part_on(m):
                self.install_one_mcp(m)

    def install_one_mcp(self, m: dict) -> None:
        key = f"mcp:{m['name']}"
        if self.mcp is None:
            self.mcp = known_mcp_servers()

        def act():
            if m.get("url"):
                cmd = ["mcp", "add", "--scope", "user", "--transport", m.get("transport", "http"), m["name"], m["url"]]
            else:
                cmd = ["mcp", "add", "--scope", "user"]
                for k, v in (m.get("env") or {}).items():
                    cmd += ["-e", f"{k}={v}"]
                cmd += [m["name"], "--", m["command"], *m.get("args", [])]
            p = claude(*cmd)
            self.done(key, p.returncode == 0, short(p.stderr or p.stdout))

        self.step(key, m["name"] in self.mcp, act)

    def install_cli(self, item: dict) -> None:
        c = item["cli"]
        if not self.part_on(c):
            return
        check = c.get("check")
        key = f"cli:{item['name']}"
        if check and f"check:{check}" in self.seen:  # two items can install the same program (e.g. gh)
            return
        if check:
            self.seen.add(f"check:{check}")
        already = bool(check) and run(check, shell=True).returncode == 0
        command = c.get(os_key())
        if not already and not command:
            self.manual(f"{item['name']}: no automatic install on this system; see {item.get('upstream', 'its docs')}")
            return
        tool = command.split()[0] if command else ""
        if not already and tool not in ("irm", "iwr") and not shutil.which(tool):
            self.manual(f"{item['name']}: needs `{tool}`, which is not installed. Install it, then run: {command}")
            return

        def act():
            # Windows runs shell=True commands in cmd.exe; PowerShell one-liners need PowerShell.
            if os_key() == "windows" and re.search(r"\b(irm|iwr|iex)\b", command):
                p = run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command])
            else:
                p = run(command, shell=True)
            self.done(key, p.returncode == 0, short(p.stderr or p.stdout))

        self.step(key, already, act)

    def install_skills(self, item: dict) -> None:
        s = item["skills"]
        key = "skills:" + ",".join(Path(rel).name for rel in s["paths"]) + f" ({s['repo']})"
        checkout, dest_root, dirname = skill_paths(s)

        def fetch() -> str:
            """Check out exactly the pinned commit; returns an error, or '' when HEAD is the pin."""
            ref = s.get("ref", "")
            if not re.fullmatch(r"[0-9a-f]{40}", ref):
                return "not pinned to a commit (skills.ref); not installing unreviewed code"
            if not dirname:
                return f"skills.repo {s['repo']!r} is not a repository"
            if not shutil.which("git"):
                return "git is not installed"
            url = s["repo"] if ("://" in s["repo"] or s["repo"].startswith("/")) else f"https://github.com/{s['repo']}.git"
            if (checkout / ".git").exists():
                origin = run(["git", "-C", str(checkout), "remote", "get-url", "origin"]).stdout.strip()
                if norm_source(origin) != norm_source(url):
                    return f"the origin of {checkout} is {origin or 'missing'}, not {url}; remove it and run again"
                if run(["git", "-C", str(checkout), "status", "--porcelain"]).stdout.strip():
                    return f"{checkout} has local changes; remove it (or move your edits out) and run again"
            else:
                checkout.mkdir(parents=True, exist_ok=True)
                for cmd in (["git", "init", "-q", str(checkout)], ["git", "-C", str(checkout), "remote", "add", "origin", url]):
                    p = run(cmd)
                    if p.returncode != 0:
                        return short(p.stderr)
            head = run(["git", "-C", str(checkout), "rev-parse", "HEAD"]).stdout.strip()
            if head != ref:
                for cmd in (
                    ["git", "-C", str(checkout), "fetch", "-q", "--depth", "1", "origin", ref],
                    ["git", "-C", str(checkout), "checkout", "-q", "--detach", "FETCH_HEAD"],
                ):
                    p = run(cmd)
                    if p.returncode != 0:
                        return short(p.stderr)
            if run(["git", "-C", str(checkout), "rev-parse", "HEAD"]).stdout.strip() != ref:
                return f"checkout is not at the pinned commit {ref}"
            return ""

        def act():
            error = fetch()
            if error:
                return self.done(key, False, error)
            missing = [rel for rel in s["paths"] if not (checkout / rel / "SKILL.md").exists()]
            if missing:  # check every folder before linking any, so a run never half-installs an item
                return self.done(key, False, f"{', '.join(missing)}: SKILL.md not found upstream")
            dest_root.mkdir(parents=True, exist_ok=True)
            for rel in s["paths"]:
                link = dest_root / Path(rel).name
                if link.is_symlink() and not link.exists():
                    link.unlink()  # a broken link from an earlier checkout
                if not link.exists():
                    try:
                        link.symlink_to(checkout / rel, target_is_directory=True)
                    except OSError as e:
                        if os_key() == "windows":
                            self.manual(
                                "Linking skills needs Windows Developer Mode (Settings > System > For developers);"
                                " turn it on and run the install again"
                            )
                        return self.done(key, False, f"cannot link {link}: {e}")
            self.done(key, True)

        names = [Path(rel).name for rel in s["paths"]]

        def upd():
            if not checkout.exists():  # linked from somewhere else (the person's own copy): leave it alone
                return True, ""
            error = fetch()  # moves to the commit the plan pins now; never to an unreviewed upstream head
            return not error, error

        self.step(key, all((dest_root / n).exists() for n in names), act, upd)

    def apply_settings(self, item: dict) -> None:
        """Merge keys into a JSON settings file (e.g. a tool's telemetry opt-out); other keys are kept."""
        for entry in item["settings"]:
            path = Path(entry["path"]).expanduser()
            key = f"settings:{entry['path']}"
            if path.is_symlink():
                self.seen.add(key)
                self.done(key, False, f"{path} is a symlink, left unchanged; set {entry['json']} in it yourself")
                continue
            try:
                current = json.loads(path.read_text()) if path.exists() else {}
            except (OSError, json.JSONDecodeError) as e:
                self.seen.add(key)
                self.done(key, False, f"cannot read {path}, left unchanged: {e}")
                continue
            if not isinstance(current, dict):
                self.seen.add(key)
                self.done(key, False, f"{path} is not a JSON object, left unchanged")
                continue
            # type-strict: 0 is not False and 1 is not True here
            already = all(k in current and type(current[k]) is type(v) and current[k] == v for k, v in entry["json"].items())

            def act(path=path, key=key, current=current, entry=entry):
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_name(path.name + ".buildstrata-tmp")
                tmp.write_text(json.dumps({**current, **entry["json"]}, indent=2) + "\n")
                os.replace(tmp, path)  # atomic: a crash leaves the old file, not half a new one
                self.done(key, True)

            self.step(key, already, act)

    def run(self) -> dict:
        # One item can need several parts (e.g. a plugin plus its MCP server and CLI): install each part present.
        parts = (
            ("plugins", self.install_plugin),
            ("mcp", self.install_mcp),
            ("cli", self.install_cli),
            ("skills", self.install_skills),
            ("settings", self.apply_settings),
        )
        for item in self.selected():
            for field, handler in parts:
                if not item.get(field):
                    continue
                if field == "settings" and item.get("plugins") and not self.dry_run and not self.has_a_plugin(item):
                    # The tool is not on this machine (its install failed or was refused): say so rather than skip silently.
                    for entry in item["settings"]:
                        self.manual(f"Once {item['name']} is installed, set {json.dumps(entry['json'])} in {entry['path']}")
                    continue
                try:
                    handler(item)
                except (subprocess.TimeoutExpired, OSError, KeyError) as e:
                    self.done(f"{field}:{item.get('name')}", False, f"{type(e).__name__}: {e}")
            for step in item.get("after_install") or []:
                if isinstance(step, dict):  # a step for one part only: {"when": ..., "step": ...}
                    if self.part_on(step):
                        self.manual(step["step"])
                else:
                    self.manual(step)
        return self.report


def print_human(r: dict) -> None:
    for title, key in (
        ("Installed", "installed"),
        ("Updated", "updated"),
        ("Already there", "skipped"),
        ("Would install", "would_install"),
    ):
        if r[key]:
            print(f"{title} ({len(r[key])}): " + ", ".join(r[key]))
    for f in r["failed"]:
        print(f"FAILED {f['item']}: {f['error']}")
    if r["manual"]:
        print("\nOnly you can do these (the installer did not wait for them):")
        for i, s in enumerate(r["manual"], 1):
            print(f"  {i}. {s}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--plan", type=Path, default=DEFAULT_PLAN)
    ap.add_argument("--include", default="", help="comma-separated item ids the project profile switches on")
    ap.add_argument("--profile", type=Path, help="project-profile.yaml: install the items its answers switch on (needs PyYAML)")
    ap.add_argument("--answers", help='the profile\'s answers as JSON, e.g. \'{"F8": "Sentry"}\' (instead of --profile)')
    ap.add_argument("--dry-run", action="store_true", help="show what would be installed; change nothing")
    ap.add_argument("--json", action="store_true", help="print the report as one JSON line")
    a = ap.parse_args()

    if not shutil.which("claude"):
        print("Claude Code's `claude` command is not on PATH. Install Claude Code first: https://code.claude.com", file=sys.stderr)
        return 2
    try:
        plan = json.loads(a.plan.read_text())
        include = {int(x) for x in a.include.split(",") if x.strip()}
        answers = json.loads(a.answers) if a.answers else {}
    except (OSError, ValueError) as e:
        print(f"Cannot read the install plan, --include or --answers: {e}", file=sys.stderr)
        return 2
    if a.profile:
        try:
            import yaml  # optional: the script otherwise needs only the standard library
        except ImportError:
            print("Reading --profile needs PyYAML. Pass the profile's answers with --answers '<json>' instead.", file=sys.stderr)
            return 2
        try:
            answers = (yaml.safe_load(a.profile.read_text()) or {}).get("answers") or {}
        except (OSError, yaml.YAMLError) as e:
            print(f"Cannot read {a.profile}: {e}", file=sys.stderr)
            return 2

    report = Installer(plan, include, a.dry_run, answers).run()
    if a.json:
        print(json.dumps(report))
    else:
        print_human(report)
    return 1 if report["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
