"""Tests for skills/doctor/scripts/doctor.py against fake `claude` and `gh` CLIs. No network, no sign-in, no model calls."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`,
# `git config` or `lefthook install` would then act on this repo (#42). tests/run.sh clears them too; this covers a
# test file run on its own. GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/doctor/scripts/doctor.py"
FIXTURES = Path(__file__).parent / "fixtures"
MP = {"source": "anthropics/claude-plugins-official", "name": "claude-plugins-official"}

PLAN = {
    "version": 1,
    "requirements": {
        "claude": {"min": "2.1.8", "why": "claude plugin list --json"},
        "python": {"min": "3.11"},
        "git": {"min": "2.31"},
        "gh": {"min": "2.57.0", "when_needed": True},
        "node": {"min": "22", "when_needed": True},
    },
    "items": [
        {"id": 2, "name": "Superpowers", "when": "always", "kind": "plugin", "marketplace": MP, "plugins": ["superpowers"]},
        {"id": 11, "name": "Context7", "when": "always", "kind": "mcp", "mcp": {"name": "ctx", "url": "https://example.invalid/mcp"}},
        {
            "id": 12,
            "name": "GitHub CLI",
            "when": "F6 = GitHub",
            "kind": "cli",
            "cli": {"macos": "brew install gh", "check": "gh --version"},
            "signin": [{"check": "gh auth status --active --hostname github.com", "if_supported": "--no-refresh", "fix": "gh auth login"}],
        },
        {"id": 21, "name": "Browser extension", "when": "always", "kind": "manual", "after_install": ["Install the extension"]},
    ],
}
GOOD = {
    "version": "2.1.358",
    "plugins": [{"id": "superpowers@claude-plugins-official", "version": "7.0.2", "scope": "user", "enabled": True}],
    "marketplaces": [{"name": "claude-plugins-official", "source": "github", "repo": "anthropics/claude-plugins-official"}],
    "mcp": {"ctx": "✔ Connected"},
}
GITHUB = '{"F6": {"value": "GitHub"}}'


def load_doctor(test: unittest.TestCase):
    """Import doctor.py in this process, and undo the import and the sys.path change when the test ends."""
    before = set(sys.modules)
    sys.path.insert(0, str(SCRIPT.parent))
    test.addCleanup(sys.path.remove, str(SCRIPT.parent))
    test.addCleanup(lambda: [sys.modules.pop(m) for m in set(sys.modules) - before])
    import doctor

    return doctor


class DoctorTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin, self.state, self.home = self.tmp / "bin", self.tmp / "state", self.tmp / "home"
        for d in (self.bin, self.state, self.home):
            d.mkdir()
        shutil.copy(FIXTURES / "fake-claude", self.bin / "claude")
        shutil.copy(FIXTURES / "fake-gh", self.bin / "gh")
        for cloud in ("az", "aws"):
            shutil.copy(FIXTURES / "fake-cloud", self.bin / cloud)
        (self.state / "gh-signed-in").touch()
        self.plan = self.tmp / "plan.json"
        self.write(PLAN, GOOD)
        self.env = {
            **os.environ,
            "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}",
            "FAKE_STATE": str(self.state),
            "HOME": str(self.home),
            "PYTHONDONTWRITEBYTECODE": "1",  # macOS's system Python (which runs the fake claude) caches under ~/Library
        }

    def write(self, plan, state):
        self.plan.write_text(json.dumps(plan))
        (self.state / "state.json").write_text(json.dumps(state))

    def doctor(self, *args, cwd=None):
        cmd = [sys.executable, "-I", str(SCRIPT), "--plan", str(self.plan), "--json", *args]
        p = subprocess.run(cmd, capture_output=True, text=True, env=self.env, timeout=120, cwd=cwd or self.tmp)
        self.assertTrue(p.stdout.strip(), p.stderr)
        return p.returncode, {c["check"]: c for c in json.loads(p.stdout.strip().splitlines()[-1])["checks"]}

    def calls(self):
        f = self.state / "calls.log"
        return f.read_text().splitlines() if f.exists() else []

    def test_a_ready_machine_has_nothing_to_fix(self):
        code, checks = self.doctor("--answers", GITHUB)
        self.assertEqual(code, 0, [c for c in checks.values() if c["status"] == "Needs fixing"])
        for name in ("claude", "python", "git", "gh", "superpowers@claude-plugins-official", "mcp:ctx", "cli:GitHub CLI", "sign-in: gh"):
            self.assertEqual(checks[name]["status"], "OK", name)

    def test_each_problem_is_reported_with_a_fix(self):
        state = {**GOOD, "plugins": [], "mcp": {"ctx": "✘ Failed to connect — HTTP 404: not found"}}
        self.write(PLAN, state)
        (self.state / "gh-signed-in").unlink()
        code, checks = self.doctor("--answers", GITHUB)
        self.assertEqual(code, 1)
        expect = {
            "superpowers@claude-plugins-official": "/buildstrata:install",
            "mcp:ctx": "run /mcp in Claude Code and look at ctx; then /buildstrata:install",
            "sign-in: gh": "gh auth login",
        }
        for name, fix in expect.items():
            self.assertEqual((checks[name]["status"], checks[name]["fix"]), ("Needs fixing", fix), name)
        self.assertIn("HTTP 404", checks["mcp:ctx"]["detail"])

    def test_a_project_only_language_server_is_checked_on_the_machine(self):
        gopls = {
            "id": 93,
            "name": "gopls-lsp",
            "when": "D1 = Go",
            "kind": "plugin",
            "marketplace": MP,
            "plugins": ["gopls-lsp"],
            "cli": {
                "macos": "go install golang.org/x/tools/gopls@latest",
                "linux": "go install x",
                "check": "definitely-not-gopls-xyz version",
            },
            "project": {"backend": "D1 = Go"},
        }
        self.write({**PLAN, "items": PLAN["items"] + [gopls]}, GOOD)
        _, checks = self.doctor("--answers", '{"D1": {"value": "Go"}}')
        line = checks["cli:gopls-lsp"]
        self.assertEqual(line["status"], "Needs fixing")
        self.assertIn("make setup", line["fix"])
        self.assertEqual(checks["project-only items"]["status"], "Could not check")
        self.assertIn("make setup", checks["project-only items"]["fix"])

    def test_a_pinned_cli_older_than_its_pin_needs_fixing(self):
        """#65, ADR 0017: doctor compares the version a pinned tool prints with its pin."""
        tool = self.bin / "pinned-tool-xyz"

        def check(prints, version="1.2.3"):
            tool.write_text(f"#!/bin/sh\necho '{prints}'\n")
            tool.chmod(0o755)
            item = {
                "id": 95,
                "name": "pinned-tool",
                "when": "always",
                "kind": "cli",
                "cli": {
                    "version": version,
                    "macos": "npm install -g x@1.2.3",
                    "linux": "npm install -g x@1.2.3",
                    "check": "pinned-tool-xyz --version",
                },
            }
            self.write({**PLAN, "items": PLAN["items"] + [item]}, GOOD)
            return self.doctor("--no-mcp")[1]["cli:pinned-tool"]

        line = check("pinned-tool 1.1.9")
        self.assertEqual((line["status"], line["fix"]), ("Needs fixing", "/buildstrata:install"))
        self.assertIn("older than the pinned 1.2.3", line["detail"])
        for prints in ("pinned-tool 1.2.3", "v1.10.0"):  # the pin, or a newer one someone chose
            with self.subTest(prints=prints):
                line = check(prints)
                self.assertEqual(line["status"], "OK")
                self.assertIn("version", line["detail"])
        self.assertEqual(check("no version here")["status"], "Could not check")
        self.assertEqual(check("2.4.0.0", version="2.4.0.1")["status"], "Needs fixing")  # four parts compare whole

    def test_project_only_plugins_are_checked_in_each_generated_repo(self):
        # #45: with a profile and generated repos, doctor checks each repo's plugins instead of "Could not check".
        gopls = {
            "id": 93,
            "name": "gopls-lsp",
            "when": "D1 = Go",
            "kind": "plugin",
            "marketplace": MP,
            "plugins": ["gopls-lsp"],
            "project": {"backend": "D1 = Go"},
        }
        ws = self.tmp / "ws"
        for name in ("shop-api", "shop-tools"):
            (ws / name / ".buildstrata").mkdir(parents=True)
            (ws / name / ".buildstrata" / "manifest.json").write_text(json.dumps({"repo": {"kind": "backend", "path": name}}))
        profile = ws / "project-profile.yaml"
        profile.write_text(
            "answers:\n  D1: {value: Go, source: user}\n"
            "repos:\n  - {name: shop-api, kind: backend, path: shop-api}\n  - {name: shop-tools, kind: backend, path: shop-tools}\n"
        )
        api = str((ws / "shop-api").resolve())
        row = {"id": "gopls-lsp@claude-plugins-official", "scope": "local", "enabled": True, "version": "1.0.0", "projectPath": api}
        self.write({**PLAN, "items": PLAN["items"] + [gopls]}, {**GOOD, "local": {api: [row]}})
        _, checks = self.doctor("--profile", str(profile))
        self.assertNotIn("project-only items", checks)
        self.assertEqual(checks["gopls-lsp@claude-plugins-official [shop-api]"]["status"], "OK")
        missing = checks["gopls-lsp@claude-plugins-official [shop-tools]"]
        self.assertEqual(missing["status"], "Needs fixing")
        self.assertEqual(missing["fix"], "cd shop-tools && make setup")
        # Nothing is left out silently: an item with an MCP server gets named on the "Could not check" line.
        nuxt = {
            "id": 90,
            "name": "Nuxt MCP",
            "when": "D1 = Go",
            "kind": "mcp",
            "mcp": {"name": "nuxt", "url": "https://example.invalid/mcp"},
            "project": {"web": "D1 = Go"},
        }
        self.write({**PLAN, "items": PLAN["items"] + [gopls, nuxt]}, {**GOOD, "local": {api: [row]}})
        _, checks = self.doctor("--profile", str(profile))
        self.assertEqual(checks["project-only items"]["status"], "Could not check")
        self.assertIn("Nuxt MCP (no generated repo holds web)", checks["project-only items"]["detail"])

    def test_the_tools_each_repo_needs_are_checked_with_their_versions(self):
        # #56: doctor reads each repo's .buildstrata/tools.json, the list make setup checks first (#48). What runs
        # comes from Buildstrata's own data/repo-tools.yaml: a repo's file names tools, it does not supply commands.
        def fake(name, prints):
            f = self.bin / name
            f.write_text(f"#!/bin/sh\necho '{prints}'\n")
            f.chmod(0o755)

        fake("go", "go version go1.20.1 darwin/arm64")
        fake("node", "v24.16.0")
        fake("uv", "uv 0.9.0")
        planted = self.tmp / "planted"
        tool = lambda i, floor, **kw: {"id": i, "floor": floor, "for": "setup", **kw}  # noqa: E731
        tools = [
            tool("go", ["1.27.5"]),
            tool("node", ["22.22.3", "24.15.0"]),
            tool("uv", ["3.12"]),
            tool("lefthook", []),
            tool("evil", [], check=["sh", "-c", f"touch {planted}"]),
            tool("go", ["1; touch x"], check=["sh", "-c", f"touch {planted}"]),
        ]
        ws = self.tmp / "ws"
        (ws / "api" / ".buildstrata").mkdir(parents=True)
        (ws / "api" / ".buildstrata" / "manifest.json").write_text(json.dumps({"repo": {"kind": "backend", "path": "api"}}))
        (ws / "api" / ".buildstrata" / "tools.json").write_text(json.dumps({"tools": tools}))
        profile = ws / "project-profile.yaml"
        profile.write_text("answers:\n  D1: {value: Go, source: user}\nrepos:\n  - {name: api, kind: backend, path: api}\n")
        # only the fakes, git and system folders: this machine's own Lefthook must not count
        dirs = [str(self.bin), str(Path(sys.executable).parent), str(Path(shutil.which("git")).parent), "/usr/bin", "/bin"]
        self.env["PATH"] = os.pathsep.join(dirs)
        _, checks = self.doctor("--profile", str(profile), "--no-mcp")
        self.assertEqual(checks["tool: Go"]["status"], "Warning", "the project needs it, Buildstrata does not")
        self.assertIn("needs 1.27.5 or later", checks["tool: Go"]["detail"])
        self.assertIn("https://go.dev/doc/install (Go 1.27.5 or later)", checks["tool: Go"]["fix"])
        self.assertEqual(checks["tool: Node.js"]["status"], "OK")
        self.assertEqual(checks["tool: uv"]["status"], "OK", "its floor is Python's, not its own")
        self.assertEqual(checks["tool: Lefthook"]["status"], "Warning")
        self.assertIn("not installed", checks["tool: Lefthook"]["detail"])
        unknown = [c for k, c in checks.items() if k.startswith("tools [api] entry")]
        self.assertEqual(len(unknown), 2, "one line per untrusted entry")
        self.assertTrue(all(c["status"] == "Could not check" and "touch" not in c["detail"] for c in unknown))
        self.assertFalse(planted.exists(), "a command from the repo's tools.json ran")
        # without a profile, nothing changes
        _, checks = self.doctor("--no-mcp")
        self.assertFalse(any(k.startswith("tool: ") for k in checks))

    def test_programs_the_profile_needs_are_warnings_before_any_repo_exists(self):
        # Before generate: the profile's answers say which programs the repos will need (Docker for F10, uv for
        # Django). Missing ones are warnings, never "Needs fixing": Buildstrata works without them.
        def fake(name, prints, code=0):
            f = self.bin / name
            f.write_text(f"#!/bin/sh\necho '{prints}'\nexit {code}\n")
            f.chmod(0o755)

        docker = self.bin / "docker"
        docker.write_text('#!/bin/sh\n[ "$1" = info ] && exit 1\necho "Docker version 29.1.0"\n')  # engine stopped
        docker.chmod(0o755)
        profile = self.tmp / "project-profile.yaml"
        profile.write_text(
            "answers:\n  D2: {value: Django, source: user}\n  F10: {value: Docker Compose, source: user}\n"
            "repos:\n  - {name: api, kind: backend, path: api, stack: Django}\n"
        )
        dirs = [str(self.bin), str(Path(sys.executable).parent), str(Path(shutil.which("git")).parent), "/usr/bin", "/bin"]
        self.env["PATH"] = os.pathsep.join(dirs)
        code, checks = self.doctor("--profile", str(profile), "--no-mcp")
        self.assertEqual(checks["tool: uv"]["status"], "Warning")
        self.assertIn("api (setup) needs it", checks["tool: uv"]["detail"])
        self.assertEqual(checks["tool: Docker"]["status"], "OK")
        self.assertEqual(checks["tool: Docker engine"]["status"], "Warning")
        self.assertIn("Docker Desktop", checks["tool: Docker engine"]["fix"])
        fake("docker", "29.1.0")  # now `docker info` answers: the engine runs
        _, checks = self.doctor("--profile", str(profile), "--no-mcp")
        self.assertEqual(checks["tool: Docker engine"]["status"], "OK")

    def test_no_cd_in_the_fix_when_run_inside_the_repo(self):
        # #60: `make setup` in a repo runs doctor with the repo's own profile copy, from the repo folder.
        gopls = {
            "id": 93,
            "name": "gopls-lsp",
            "when": "D1 = Go",
            "kind": "plugin",
            "marketplace": MP,
            "plugins": ["gopls-lsp"],
            "project": {"backend": "D1 = Go"},
        }
        repo = self.tmp / "api"
        (repo / ".buildstrata").mkdir(parents=True)
        (repo / ".buildstrata" / "manifest.json").write_text(json.dumps({"repo": {"kind": "backend", "path": "api"}}))
        (repo / "project-profile.yaml").write_text("answers:\n  D1: {value: Go, source: user}\n")
        self.write({**PLAN, "items": PLAN["items"] + [gopls]}, GOOD)
        cmd = [sys.executable, "-I", str(SCRIPT), "--plan", str(self.plan), "--json", "--no-mcp", "--profile", "project-profile.yaml"]
        p = subprocess.run(cmd, capture_output=True, text=True, env=self.env, timeout=120, cwd=repo)
        checks = {c["check"]: c for c in json.loads(p.stdout.strip().splitlines()[-1])["checks"]}
        self.assertEqual(checks["gopls-lsp@claude-plugins-official [api]"]["fix"], "make setup")

    def test_a_repo_path_is_quoted_in_the_fix(self):
        # The fix is pasted into a shell, and a repo path from the profile may hold spaces or `;`.
        gopls = {
            "id": 93,
            "name": "gopls-lsp",
            "when": "D1 = Go",
            "kind": "plugin",
            "marketplace": MP,
            "plugins": ["gopls-lsp"],
            "project": {"backend": "D1 = Go"},
        }
        ws, name = self.tmp / "ws", "shop api;touch x"
        (ws / name / ".buildstrata").mkdir(parents=True)
        (ws / name / ".buildstrata" / "manifest.json").write_text(json.dumps({"repo": {"kind": "backend", "path": name}}))
        profile = ws / "project-profile.yaml"
        profile.write_text(f"answers:\n  D1: {{value: Go, source: user}}\nrepos:\n  - {{name: api, kind: backend, path: '{name}'}}\n")
        self.write({**PLAN, "items": PLAN["items"] + [gopls]}, GOOD)
        _, checks = self.doctor("--profile", str(profile))
        self.assertEqual(checks[f"gopls-lsp@claude-plugins-official [{name}]"]["fix"], "cd 'shop api;touch x' && make setup")

    def test_an_mcp_server_that_needs_a_sign_in(self):
        self.write(PLAN, {**GOOD, "mcp": {"ctx": "! Needs authentication"}})
        _, checks = self.doctor()
        self.assertEqual(checks["mcp:ctx"]["fix"], "run /mcp in Claude Code, select ctx and sign in")

    def test_versions_below_the_floor(self):
        self.write(PLAN, {**GOOD, "version": "2.1.7"})
        self.env["FAKE_GH_VERSION"] = "2.40.0"
        _, checks = self.doctor("--answers", GITHUB)
        self.assertEqual(checks["claude"]["status"], "Needs fixing")
        self.assertIn("needs 2.1.8 or later (claude plugin list --json)", checks["claude"]["detail"])
        self.assertEqual(checks["gh"]["status"], "Needs fixing")

    def test_gh_is_checked_only_when_a_selected_item_needs_it(self):
        _, checks = self.doctor()  # F6 unanswered: the GitHub item is not selected
        self.assertNotIn("gh", checks)
        self.assertNotIn("sign-in: gh", checks)

    def test_what_cannot_be_verified_is_never_ok(self):
        _, checks = self.doctor()
        self.assertEqual(checks["superpowers@claude-plugins-official is current"]["status"], "Could not check")
        self.assertEqual(checks["Browser extension"]["status"], "Could not check")
        plan = {
            **PLAN,
            "items": [
                {
                    **PLAN["items"][2],
                    "when": "always",
                    "cli": {"check": "gh --version"},
                    "signin": [{"check": "nosuchtool-xyz auth status", "fix": "nosuchtool-xyz login"}],
                }
            ],
        }
        self.write(plan, GOOD)
        _, checks = self.doctor()
        self.assertEqual(checks["sign-in: nosuchtool-xyz"]["status"], "Could not check")
        self.write(PLAN, GOOD)
        (self.state / "calls.log").unlink()
        _, checks = self.doctor("--no-mcp")
        self.assertEqual(checks["MCP servers"]["status"], "Could not check")
        self.assertNotIn("claude mcp list", self.calls())

    def marketplace_copy(self, version):
        copy = self.home / "mp"
        (copy / ".claude-plugin").mkdir(parents=True, exist_ok=True)
        (copy / ".claude-plugin/marketplace.json").write_text(json.dumps({"plugins": [{"name": "superpowers", "version": version}]}))
        known = self.home / ".claude/plugins/known_marketplaces.json"
        known.parent.mkdir(parents=True, exist_ok=True)
        known.write_text(json.dumps({"claude-plugins-official": {"installLocation": str(copy), "lastUpdated": "2026-12-20T00:00:00Z"}}))

    def test_a_newer_version_in_the_local_marketplace_copy_needs_fixing(self):
        self.marketplace_copy("7.1.0")
        _, checks = self.doctor()
        line = checks["superpowers@claude-plugins-official"]
        self.assertEqual(line["status"], "Needs fixing")
        self.assertIn("the marketplace lists 7.1.0 (as of 2026-12-20)", line["detail"])

    def skill_checkout(self, own_copy=False):
        """A pinned skill checkout as the installer leaves it, linked into ~/.claude/skills; returns the plan item."""
        repo = self.home / ".claude/buildstrata/skill-repos/example__skills"
        (repo / "skills/retro").mkdir(parents=True)
        (repo / "skills/retro/SKILL.md").write_text("---\nname: retro\n---\n")
        env = {k: v for k, v in self.env.items() if not k.startswith("GIT_")}
        git = ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=test"]
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "x"]):
            subprocess.run([*git, *args], check=True, env=env)
        ref = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True, env=env).stdout.strip()
        (self.home / ".claude/skills").mkdir(parents=True, exist_ok=True)
        target = repo / "skills/retro"
        if own_copy:
            target = self.home / "mine/retro"
            target.mkdir(parents=True)
            (target / "SKILL.md").write_text("mine\n")
        (self.home / ".claude/skills/retro").symlink_to(target, target_is_directory=True)
        return {
            "id": 51,
            "name": "retro",
            "when": "always",
            "kind": "skills",
            "skills": {"repo": "example/skills", "ref": ref, "paths": ["skills/retro"]},
        }

    def snapshot(self):
        return {
            p.relative_to(self.home).as_posix(): (
                p.read_bytes() if p.is_file() and not p.is_symlink() else str(p.readlink()) if p.is_symlink() else None
            )
            for p in sorted(self.home.rglob("*"))
        }

    def test_skill_checkouts(self):
        item = self.skill_checkout()
        self.write({**PLAN, "items": [item]}, GOOD)
        _, checks = self.doctor("--no-mcp")
        self.assertEqual(checks["skills:retro"]["status"], "OK")
        self.write({**PLAN, "items": [{**item, "skills": {**item["skills"], "ref": "0" * 40}}]}, GOOD)
        _, checks = self.doctor("--no-mcp")
        self.assertEqual(checks["skills:retro"]["status"], "Needs fixing")

    def test_a_skill_linked_from_your_own_copy_is_not_ok(self):
        item = self.skill_checkout(own_copy=True)
        self.write({**PLAN, "items": [item]}, GOOD)
        _, checks = self.doctor("--no-mcp")
        self.assertEqual(checks["skills:retro"]["status"], "Could not check")

    def test_an_older_or_odd_version_in_the_marketplace_copy_is_not_a_problem(self):
        for listed in ("7.0.1", "b74220d41142"):
            with self.subTest(listed=listed):
                self.marketplace_copy(listed)
                _, checks = self.doctor()
                self.assertEqual(checks["superpowers@claude-plugins-official"]["status"], "OK")
                self.assertEqual(checks["superpowers@claude-plugins-official is current"]["status"], "Could not check")

    def test_mcp_list_that_exits_1_still_reports_its_servers(self):
        self.write(PLAN, {**GOOD, "mcp": {"ctx": "✘ Failed to connect — boom"}, "mcp_exit": 1})
        _, checks = self.doctor()
        self.assertEqual(checks["mcp:ctx"]["status"], "Needs fixing")
        self.write(PLAN, {**GOOD, "mcp": {}, "mcp_exit": 1})
        _, checks = self.doctor()
        self.assertEqual(checks["MCP servers"]["status"], "Could not check")

    def test_mcp_list_runs_from_the_home_folder_not_the_project(self):
        project = self.tmp / "project"
        project.mkdir()
        subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(self.plan), "--json"],
            capture_output=True,
            text=True,
            env=self.env,
            cwd=project,
            timeout=120,
        )
        self.assertIn(f"mcp list cwd={self.home.resolve()}", (self.state / "cwd.log").read_text())

    def test_it_changes_nothing(self):
        skill = self.skill_checkout()
        settings = self.home / ".toolrc"
        settings.write_text('{"telemetry": true}\n')
        plan = {
            **PLAN,
            "items": [
                *PLAN["items"],
                skill,
                {
                    "id": 70,
                    "name": "tool",
                    "when": "always",
                    "kind": "plugin",
                    "marketplace": MP,
                    "plugins": [],
                    "settings": [{"path": str(settings), "json": {"telemetry": False}}],
                },
                {
                    "id": 40,
                    "name": "AWS",
                    "when": "always",
                    "kind": "plugin",
                    "marketplace": MP,
                    "plugins": [],
                    "signin": [{"check": "aws sts get-caller-identity", "fix": "aws sso login"}],
                },
            ],
        }
        (self.state / "gh-signed-in").unlink()  # sign-in problems must not lead to a sign-in attempt
        self.write(plan, {**GOOD, "plugins": []})
        before = self.snapshot()
        _, checks = self.doctor("--answers", GITHUB)
        self.assertEqual(checks["settings:" + str(settings)]["status"], "Needs fixing")
        self.assertEqual(checks["sign-in: aws"]["status"], "Needs fixing")
        self.assertEqual(self.snapshot(), before)  # every file, the checkout's .git/index included, byte for byte
        writes = ("install", "update", "add", "remove", "enable", "disable", "login", "logout", "refresh")
        for call in self.calls():
            words = set(call.split())
            self.assertFalse(words & set(writes), call)
        self.assertIn("gh auth status --active --hostname github.com --no-refresh", self.calls())

    def test_read_commands_that_fail_give_could_not_check(self):
        self.write(PLAN, {**GOOD, "fail": ["plugin list", "mcp list", "plugin marketplace list"]})
        code, checks = self.doctor()
        self.assertEqual(checks["superpowers@claude-plugins-official"]["status"], "Could not check")
        self.assertEqual(checks["MCP servers"]["status"], "Could not check")
        self.assertEqual(code, 0)  # nothing is known to need fixing

    def test_an_unverified_marketplace_source_is_not_ok(self):
        self.write(PLAN, {**GOOD, "fail": ["plugin marketplace list"]})
        _, checks = self.doctor()
        self.assertEqual(checks["superpowers@claude-plugins-official"]["status"], "Could not check")

    def test_only_a_connected_server_is_ok(self):
        for status in ("✘ Not connected", "✘ Failed to connect — x - y", "⏸ Pending approval (run `claude`)"):
            with self.subTest(status=status):
                self.write(PLAN, {**GOOD, "mcp": {"ctx": status}})
                _, checks = self.doctor()
                self.assertEqual(checks["mcp:ctx"]["status"], "Needs fixing")
        self.write(PLAN, {**GOOD, "mcp": {"ctx": "something new"}})
        _, checks = self.doctor()
        self.assertNotEqual(checks.get("mcp:ctx", {}).get("status"), "OK")

    def test_blocked_and_turned_off_servers(self):
        self.write(PLAN, {**GOOD, "mcp": {"ctx": "⊘ Blocked by enterprise managed policy"}})
        _, checks = self.doctor()
        self.assertEqual(checks["mcp:ctx"]["status"], "Needs fixing")
        self.assertIn("managed settings", checks["mcp:ctx"]["fix"])
        self.write(PLAN, {**GOOD, "mcp": {"ctx": "⏸ Pending approval (run `claude`)"}})
        _, checks = self.doctor()
        self.assertEqual(checks["mcp:ctx"]["fix"], "run /mcp in Claude Code and approve ctx")
        self.write(PLAN, {**GOOD, "mcp": {"ctx": "⊘ Disabled"}})
        _, checks = self.doctor()
        self.assertEqual(checks["mcp:ctx"]["status"], "Needs fixing")  # the plan uses it
        plugin = {**GOOD["plugins"][0], "mcpServers": {"srv": {"type": "http"}}, "mcpServerNamespace": "superpowers"}
        self.write(PLAN, {**GOOD, "plugins": [plugin], "mcp": {"ctx": "✔ Connected", "plugin:superpowers:srv": "⊘ Disabled"}})
        _, checks = self.doctor()
        self.assertEqual(checks["mcp:plugin:superpowers:srv"]["status"], "Could not check")  # maybe off on purpose

    def test_a_bad_minimum_version_in_a_hand_edited_plan_exits_2(self):
        self.write({**PLAN, "requirements": {"python": {"min": "3.x"}}}, GOOD)
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(self.plan), "--json", "--no-mcp"],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=120,
        )
        self.assertEqual(p.returncode, 2, p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_plugin_list_is_read_once(self):
        self.doctor("--no-mcp")
        self.assertEqual(sum("plugin list" in c for c in self.calls()), 1, self.calls())

    def test_versions_of_different_lengths_compare_padded(self):
        doctor = load_doctor(self)
        self.assertFalse(doctor.older((2, 57), (2, 57, 0)))
        self.assertTrue(doctor.older((2, 56), (2, 57, 0)))
        self.assertFalse(doctor.older((22, 1), (22,)))

    def test_servers_that_plugins_bring_are_checked(self):
        plugin = {**GOOD["plugins"][0], "mcpServers": {"srv": {"type": "http"}}, "mcpServerNamespace": "superpowers"}
        self.write(PLAN, {**GOOD, "plugins": [plugin], "mcp": {"ctx": "✔ Connected", "plugin:superpowers:srv": "! Needs authentication"}})
        _, checks = self.doctor()
        # #50: a plugin's connector waiting for its first sign-in is optional, not a problem
        self.assertEqual(checks["mcp:plugin:superpowers:srv"]["status"], "Optional")
        # #73 (g): a connector its plugin lists that Claude Code does not show here (a claude.ai one, say) is
        # optional too: Buildstrata does not rely on it. Never OK, since nothing was seen.
        self.write(PLAN, {**GOOD, "plugins": [plugin]})
        _, checks = self.doctor()
        self.assertEqual(checks["mcp:plugin:superpowers:srv"]["status"], "Optional")

    def test_plugin_connectors_without_a_loop_or_duplicates(self):
        # #50: no /buildstrata:install fix for what install cannot change, and a server two plugins bring is
        # listed once by Claude Code, so the second plugin's copy is not reported as unseen.
        a = {
            **GOOD["plugins"][0],
            "mcpServers": {"slack": {"type": "http"}, "asana": {"type": "http"}},
            "mcpServerNamespace": "superpowers",
        }
        b = {"id": "ops@claude-plugins-official", "version": "1.0.0", "scope": "user", "enabled": True}
        b |= {"mcpServers": {"slack": {"type": "http"}}, "mcpServerNamespace": "ops"}
        plan = {
            **PLAN,
            "items": PLAN["items"] + [{"id": 30, "name": "Ops", "when": "always", "kind": "plugin", "marketplace": MP, "plugins": ["ops"]}],
        }
        mcp = {
            "ctx": "✔ Connected",
            "plugin:superpowers:slack": "! Needs authentication",
            "plugin:superpowers:asana": "✘ Failed to connect — Incompatible auth server: does not support dynamic client registration",
        }
        self.write(plan, {**GOOD, "plugins": [a, b], "mcp": mcp})
        code, checks = self.doctor()
        asana = checks["mcp:plugin:superpowers:asana"]
        self.assertEqual(asana["status"], "Optional")
        self.assertNotIn("/buildstrata:install", asana.get("fix", ""))
        self.assertNotIn("mcp:plugin:ops:slack", checks)
        self.assertEqual(code, 0, [c for c in checks.values() if c["status"] == "Needs fixing"])

    def test_sign_ins_that_cannot_be_verified_are_never_ok(self):
        plan = {
            **PLAN,
            "items": [
                {
                    "id": 39,
                    "name": "Azure",
                    "when": "always",
                    "kind": "plugin",
                    "marketplace": MP,
                    "plugins": [],
                    "signin": [{"check": "az account show", "fix": "az login", "verifies": False, "note": "a cached account exists"}],
                },
                {
                    "id": 64,
                    "name": "Forge CLI",
                    "when": "always",
                    "kind": "cli",
                    "cli": {"check": "git --version"},
                    "signin": [{"unverifiable": "needs consent and the network", "fix": "forge login"}],
                },
            ],
        }
        (self.state / "az-signed-in").touch()
        self.write(plan, GOOD)
        _, checks = self.doctor("--no-mcp")
        self.assertEqual((checks["sign-in: az"]["status"], checks["sign-in: az"]["detail"]), ("Could not check", "a cached account exists"))
        self.assertEqual(checks["sign-in: Forge CLI"]["status"], "Could not check")
        (self.state / "az-signed-in").unlink()
        _, checks = self.doctor("--no-mcp")
        self.assertEqual(checks["sign-in: az"]["status"], "Needs fixing")

    def test_a_gh_too_old_is_not_asked_about_its_sign_in(self):
        self.env["FAKE_GH_VERSION"] = "2.40.0"
        _, checks = self.doctor("--answers", GITHUB)
        self.assertEqual(checks["sign-in: gh"]["status"], "Could not check")
        self.assertFalse(any(c.startswith("gh auth status --active") for c in self.calls()))

    def test_bad_answers_exit_2(self):
        p = subprocess.run(
            [sys.executable, "-I", str(SCRIPT), "--plan", str(self.plan), "--answers", "[1]"], capture_output=True, text=True, env=self.env
        )
        self.assertEqual(p.returncode, 2)

    def test_missing_pyyaml_is_reported_with_a_fix(self):
        doctor = load_doctor(self)

        real = doctor.run

        def no_yaml(cmd, timeout=doctor.TIMEOUT):
            if cmd[-2:] == ["-c", "import yaml"]:
                return subprocess.CompletedProcess(cmd, 1, "", "ModuleNotFoundError: No module named 'yaml'")
            return real(cmd, timeout)

        with (
            mock.patch.dict(os.environ, self.env),
            mock.patch.object(doctor.install, "CHILD_ENV", self.env),  # captured when install.py was imported
            mock.patch.object(doctor, "run", no_yaml),
        ):
            lines = doctor.Doctor(PLAN, set(), {}, check_mcp=False).run()
        line = next(x for x in lines if x["check"] == "PyYAML")
        self.assertEqual(line["status"], "Needs fixing")
        self.assertIn("pyyaml", line["fix"].lower())

    def test_it_runs_without_pyyaml(self):
        code = SCRIPT.read_text() + (ROOT / "skills/install/scripts/install.py").read_text()
        self.assertNotIn("\nimport yaml", code)  # only imported inside --profile handling
        p = subprocess.run(
            [sys.executable, "-I", "-S", str(SCRIPT), "--plan", str(self.plan), "--json", "--no-mcp"],
            capture_output=True,
            text=True,
            env=self.env,
            timeout=120,
        )  # -S: no site-packages, so no PyYAML
        self.assertIn(p.returncode, (0, 1), p.stderr)
        self.assertIn('"checks"', p.stdout)

    def test_no_claude_exits_2(self):
        env = {**self.env, "PATH": str(self.tmp / "empty")}
        p = subprocess.run([sys.executable, "-I", str(SCRIPT), "--plan", str(self.plan)], capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 2)
        self.assertIn("Install Claude Code first", p.stderr)


class TrialFixesTest(unittest.TestCase):
    """What the group 1 trial found (#73, #74). Borrows DoctorTest's fake machine, not its tests."""

    setUp, write, doctor = DoctorTest.setUp, DoctorTest.write, DoctorTest.doctor

    def plugin_with_hooks(self, command: dict) -> dict:
        root = self.tmp / "plugin-cache" / "mem"
        (root / "hooks").mkdir(parents=True)
        (root / "hooks" / "hooks.json").write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "", "hooks": [command]}]}}))
        return {"id": "mem@other", "version": "1.0.0", "scope": "user", "enabled": True, "installPath": str(root)}

    def test_a_plugin_whose_hooks_call_a_missing_program_needs_fixing(self):
        # #74: claude-mem's hooks ran `claude-mem`, which a plugin install does not put on PATH, and doctor said fine
        plugin = self.plugin_with_hooks({"type": "command", "command": "no-such-program-here", "args": ["hook"]})
        self.write(PLAN, {**GOOD, "plugins": GOOD["plugins"] + [plugin]})
        code, checks = self.doctor()
        line = checks["hooks: mem@other"]
        self.assertEqual(line["status"], "Needs fixing")
        self.assertIn("`no-such-program-here`", line["detail"])
        self.assertIn("claude plugin disable mem@other", line["fix"])
        self.assertEqual(code, 1)

    def test_hooks_that_start_from_a_path_or_a_found_program_are_fine(self):
        found = self.plugin_with_hooks({"type": "command", "command": "claude --version"})
        self.write(PLAN, {**GOOD, "plugins": GOOD["plugins"] + [found]})
        _, checks = self.doctor()
        self.assertNotIn("hooks: mem@other", checks)
        doctor = load_doctor(self)
        root = self.tmp / "p2"
        (root / "hooks").mkdir(parents=True)
        hooks = [
            {"type": "command", "command": "${CLAUDE_PLUGIN_ROOT}/run.sh"},
            {"type": "command", "command": "/bin/sh -c 'x'"},
            {"type": "command", "command": "node script.js"},
            {"type": "command", "command": 'cd "$CLAUDE_PLUGIN_ROOT" && node x.js'},  # a builtin, not a program
            {"type": "prompt", "prompt": "not a program"},
        ]
        (root / "hooks" / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": hooks}]}}))
        self.assertEqual(doctor.hook_programs(root), {"node"})
        self.assertEqual(doctor.hook_programs(self.tmp / "nothing-here"), set())

    def test_exit_zero_keeps_a_run_with_problems_from_failing(self):
        # #73 (b): Claude Code shows any non-zero exit as a failed call
        self.write(PLAN, {**GOOD, "plugins": []})
        code, checks = self.doctor("--exit-zero")
        self.assertEqual(checks["superpowers@claude-plugins-official"]["status"], "Needs fixing")
        self.assertEqual(code, 0)

    def test_the_folder_profile_is_used_without_being_named(self):
        # #73 (a): the skill no longer reads the file first to see whether it is there
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("needs PyYAML")
        folder = self.tmp / "project"
        folder.mkdir()
        (folder / "project-profile.yaml").write_text("answers:\n  F6:\n    value: GitHub\n")
        _, checks = self.doctor(cwd=folder)
        self.assertIn("sign-in: gh", checks)
        _, checks = self.doctor()  # no profile in the folder: the core set only
        self.assertNotIn("sign-in: gh", checks)

    def test_an_optional_manual_item_is_optional_not_unchecked(self):
        plan = {
            **PLAN,
            "items": PLAN["items"]
            + [
                {
                    "id": 70,
                    "name": "Memory",
                    "when": "always",
                    "kind": "manual",
                    "optional": True,
                    "after_install": ["Optional, memory: run its installer", "Optional, memory: turn off analytics"],
                }
            ],
        }
        self.write(plan, GOOD)
        _, checks = self.doctor()
        line = checks["Memory"]
        self.assertEqual(line["status"], "Optional")
        self.assertEqual(line["detail"], "set up by hand, only if you want it")  # stable for --json readers (review of #77)
        self.assertTrue(line["fix"].startswith("memory: run its installer"), line["fix"])
        self.assertIn("1 more step", line["fix"])
        self.assertEqual(checks["Browser extension"]["status"], "Could not check")

    def test_a_plugin_synced_from_the_claude_account_counts_as_there(self):
        """#76: `name@synced` (scope synced) loads already; one turned off does not."""
        synced = {"id": "superpowers@synced", "scope": "synced", "enabled": True, "version": "unknown"}
        self.write(PLAN, {**GOOD, "plugins": [synced]})
        _, checks = self.doctor()
        line = checks["superpowers@claude-plugins-official"]
        self.assertEqual((line["status"], line["detail"]), ("OK", "synced from your Claude account (matched by name), version unknown"))
        self.assertNotIn("superpowers@claude-plugins-official is current", checks)  # the sync keeps it current
        self.write(PLAN, {**GOOD, "plugins": [{**synced, "enabled": False}]})
        _, checks = self.doctor()
        self.assertEqual(checks["superpowers@claude-plugins-official"]["status"], "Needs fixing")
        # one the organization requires loads even when turned off (ADR 0020)
        self.write(PLAN, {**GOOD, "plugins": [{**synced, "enabled": False, "requiredByOrganization": True}]})
        _, checks = self.doctor()
        self.assertEqual(checks["superpowers@claude-plugins-official"]["status"], "OK")
        # an answer that is not a list is no answer: Not checked, never "not installed" (review of #77)
        self.write(PLAN, {**GOOD, "plugins": {"error": "something went wrong"}})
        _, checks = self.doctor()
        self.assertEqual(checks["superpowers@claude-plugins-official"]["status"], "Could not check")
        # its hooks run from its own folder, so they are checked too
        hooks = self.home / "synced-sp" / "hooks"
        hooks.mkdir(parents=True)
        (hooks / "hooks.json").write_text(json.dumps({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "nope-not-here x"}]}]}}))
        self.write(PLAN, {**GOOD, "plugins": [{**synced, "installPath": str(hooks.parent)}]})
        _, checks = self.doctor()
        self.assertEqual(checks["hooks: superpowers@synced"]["status"], "Needs fixing")

    def test_the_report_gives_the_verdict_and_leaves_out_empty_sections(self):
        doctor = load_doctor(self)
        doctor.version_of_buildstrata = lambda: "9.9.9"
        ok = [{"check": "claude", "status": "OK", "detail": "version 2.1.358"}, {"check": "a@m", "status": "OK", "detail": "x"}]
        text = doctor.render(ok, None)
        self.assertTrue(text.startswith("Nothing to fix."), text)
        self.assertIn("▓" * doctor.METER + "  2 of 2 checks", text)
        self.assertIn("claude 2.1.358", text)
        for empty in ("❌", "🟡", "⚪", "none", "Not checked", "Optional", "To fix"):
            self.assertNotIn(empty, text)
        fixes = [{"check": f"p{i}@m", "status": "Needs fixing", "detail": "not installed", "fix": "/buildstrata:install"} for i in range(3)]
        text = doctor.render(ok + fixes, "project-profile.yaml")
        self.assertTrue(text.startswith("Next step: run /buildstrata:install. It fixes all 3 problems below."), text)
        self.assertIn("2 of 5 checks", text)  # the meter counts what is in place out of what should be
        self.assertIn("Plugins     ❌  1 of 4    3 not installed yet", text)
        self.assertIn("not installed: p0, p1, p2", text)  # the names, together, below the scoreboard
        self.assertEqual(text.count("/buildstrata:install"), 1, text)  # one fix shared by three lines is said once
        self.assertNotIn("\033[", text)  # no colour codes unless asked for
        # #98: with a "To fix" list, it names every problem, also the one a scoreboard row already gives in full
        skill = {"check": "skill:retro", "status": "Needs fixing", "detail": "not linked", "fix": "/buildstrata:install"}
        text = doctor.render(ok + fixes + [skill], None)
        to_fix = text.split("To fix", 1)[1]
        self.assertIn("p0, p1, p2", to_fix)
        self.assertIn("retro", to_fix)
        self.assertIn("\033[31m", doctor.render(ok + fixes, None, colour=True))
        # review of #77: colour codes do not count toward the width, so coloured lines wrap where plain ones do
        strip = lambda t: re.sub(r"\033\[[0-9;]*m", "", t)  # noqa: E731
        many = ok + [{**x, "check": f"plugin-with-a-long-name-{i}@m"} for i, x in enumerate(fixes * 8)]
        self.assertEqual(strip(doctor.render(many, None, colour=True)), doctor.render(many, None))
        prose = [{"check": "tool:go", "status": "Needs fixing", "detail": "not found", "fix": "install Go 1.24 from go.dev."}]
        self.assertTrue(doctor.render(prose, None).startswith("Next step: install Go 1.24 from go.dev. It fixes"))
        self.assertNotIn("checks", doctor.render([], None))  # nothing checked: no "0 of 0" meter
        # review of #77: full only when nothing is left, empty only when nothing is done
        self.assertEqual(doctor.cells(59, 60), doctor.METER - 1)
        self.assertEqual(doctor.cells(1, 60), 1)
        self.assertEqual((doctor.cells(0, 5), doctor.cells(5, 5), doctor.cells(0, 0)), (0, doctor.METER, doctor.METER))
        dotted = [{"check": "x@m", "status": "Optional", "detail": "ends in a period.", "fix": "do it"}]
        self.assertNotIn("..", doctor.render(dotted, None))
        self.assertTrue(all(len(line) <= doctor.WIDTH for line in text.splitlines()), text)
        # optional and unchecked items never count against the meter
        extra = [
            {"check": "mcp:plugin:c7:c7", "status": "Optional", "detail": "sign in when you first use it", "fix": "run /mcp"},
            {"check": "a@m is current", "status": "Could not check", "detail": "no refresh"},
        ]
        text = doctor.render(ok + extra, None)
        self.assertIn("2 of 2 checks", text)
        self.assertIn("Optional    🟡  1         c7", text)
        self.assertIn("Not checked ⚪  1         whether 1 plugins are the newest", text)
        # different fixes: a numbered list, the biggest first
        mixed = fixes + [{"check": "sign-in: gh", "status": "Needs fixing", "detail": "not signed in", "fix": "gh auth login"}]
        text = doctor.render(ok + mixed, None)
        self.assertIn("Next steps:\n  1. /buildstrata:install (fixes 3)\n  2. gh auth login (fixes 1)", text)
        self.assertIn("gh: not signed in", text)
        # the footer says what was checked: never "the core set" for an answers run (review of #73)
        self.assertIn("with the answers passed in", doctor.render(ok, "answers"))
        self.assertIn("reading other.yaml needs PyYAML", doctor.render(ok, "core:other.yaml"))
        long = [{"check": "cli:gh", "status": "OK", "detail": "x"}]
        self.assertIn("CLIs        ✅  1 of 1    gh", doctor.render(long, None))
        self.assertTrue(all(len(name) < doctor.LABEL for name, _ in doctor.AREAS))  # every area name fits its column


if __name__ == "__main__":
    unittest.main()
