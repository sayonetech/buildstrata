"""Tests for skills/bootstrap/scripts/repo_tools.py: the programs a generated repo needs (#48, #56)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Run from a git hook, git exports GIT_DIR and more, pointing at this repo (#42). This file runs no git, but keeps the
# same block as every test file that names git tools, so tests/hooks/test-git-env.sh can check them all alike.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import repo_tools  # noqa: E402
from packs import load_packs  # noqa: E402

PACKS = load_packs(ROOT / "stack-packs")
LEFTHOOK = {"I9": {"value": "Lefthook (format, lint, secret scan)"}}


class ToolsForTest(unittest.TestCase):
    def test_every_toolchain_and_tool_is_described(self):
        data = repo_tools.load()
        for pack in PACKS.values():
            self.assertIn(pack["toolchain"]["name"], data["toolchains"], pack["id"])
        named = {t for tools in data["toolchains"].values() for t in tools}
        named |= {e["tool"] for extras in data["packs"].values() for e in extras} | {e["tool"] for e in data["answers"]}
        self.assertLessEqual(named, set(data["tools"]))

    def test_a_node_pack_needs_node_at_its_floor_and_its_exact_pnpm(self):
        pack = PACKS["react-vite"]
        tools = {t["id"]: t for t in repo_tools.tools_for([(pack, "")], {})}
        self.assertEqual(tools["node"]["floor"], pack["toolchain"]["floor"])
        self.assertEqual(tools["pnpm"]["floor"], [pack["toolchain"]["pnpm"]])
        self.assertIn(f"pnpm@{pack['toolchain']['pnpm']}", tools["pnpm"]["install"])
        self.assertEqual({t["for"] for t in tools.values()}, {"setup"})

    def test_answers_add_lefthook_for_setup_and_docker_for_containers(self):
        answers = LEFTHOOK | {"F11": {"value": "Dockerfile per app + docker-compose for the full stack"}}
        tools = {t["id"]: t for t in repo_tools.tools_for([], answers)}
        self.assertEqual(tools["lefthook"]["for"], "setup")
        self.assertEqual(tools["docker"]["for"], "containers")
        self.assertNotIn("lefthook", {t["id"] for t in repo_tools.tools_for([], {"I9": {"value": "None"}})})

    def test_go_lint_tool_does_not_stop_setup(self):
        tools = {t["id"]: t for t in repo_tools.tools_for([(PACKS["go"], "")], {})}
        self.assertEqual(tools["golangci-lint"]["for"], "make lint")
        self.assertNotIn("golangci-lint", repo_tools.check_script(list(tools.values())))

    def test_rust_coverage_tool_only_with_a_gate(self):
        ids = [t["id"] for t in repo_tools.tools_for([(PACKS["rust"], "")], {})]
        self.assertNotIn("cargo-llvm-cov", ids)
        tools = {t["id"]: t for t in repo_tools.tools_for([(PACKS["rust"], "")], {}, coverage=True)}
        self.assertEqual(tools["cargo-llvm-cov"]["for"], "make coverage")
        self.assertNotIn("cargo-llvm-cov", repo_tools.check_script(list(tools.values())))

    def test_two_parts_with_one_toolchain_list_it_once(self):
        both = [(PACKS["nextjs"], "apps/web/"), (PACKS["nestjs"], "apps/backend/")]
        ids = [t["id"] for t in repo_tools.tools_for(both, {})]
        self.assertEqual(ids, ["node", "pnpm"])

    def test_tools_json_round_trips(self):
        tools = repo_tools.tools_for([(PACKS["go"], "")], LEFTHOOK)
        self.assertEqual(json.loads(repo_tools.tools_json(tools))["tools"], tools)


@unittest.skipUnless(shutil.which("sh"), "no sh")
class CheckScriptTest(unittest.TestCase):
    """The generated script names every missing program, with how to get it, and stops setup (#48)."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        for tool in ("grep", "awk", "head"):  # what the version check runs; no program under test is linked
            os.symlink(shutil.which(tool), self.bin / tool)
        script = repo_tools.check_script(repo_tools.tools_for([(PACKS["go"], "")], LEFTHOOK))
        self.script = self.dir / "check-tools.sh"
        self.script.write_text(script)

    def run_script(self):
        # PATH holds only the fake programs, so nothing on this machine counts as installed
        env = {"PATH": str(self.bin), "HOME": str(self.dir)}
        return subprocess.run([shutil.which("sh"), str(self.script)], capture_output=True, text=True, env=env, timeout=30)

    def fake(self, name, version="99.0.0"):
        f = self.bin / name
        f.write_text(f"#!/bin/sh\necho '{name} version {version}'\n")
        f.chmod(0o755)

    def test_names_each_missing_program_and_stops(self):
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        floor = PACKS["go"]["toolchain"]["floor"][0]
        self.assertIn(f"Go: https://go.dev/doc/install (Go {floor} or later)", done.stdout)
        self.assertIn("Lefthook: npm install -g lefthook", done.stdout)
        self.assertIn("Install or update them, then run make setup again.", done.stdout)

    def test_passes_quietly_when_all_are_there(self):
        self.fake("go")
        self.fake("lefthook")
        done = self.run_script()
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_an_old_version_is_named_with_what_was_found(self):
        floor = PACKS["go"]["toolchain"]["floor"][0]
        major, minor = floor.split(".")[:2]
        self.fake("go", f"{major}.{int(minor) - 1}.0")
        self.fake("lefthook")
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertIn(f"(found {major}.{int(minor) - 1}.0)", done.stdout)

    def test_a_newer_major_passes(self):
        self.fake("go", "99.1")
        self.fake("lefthook")
        self.assertEqual(self.run_script().returncode, 0)

    def test_one_missing_is_still_named(self):
        self.fake("go")
        done = self.run_script()
        self.assertEqual(done.returncode, 1)
        self.assertNotIn("Go:", done.stdout)
        self.assertIn("Lefthook", done.stdout)


if __name__ == "__main__":
    unittest.main()
