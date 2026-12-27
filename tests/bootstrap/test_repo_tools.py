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
        script = repo_tools.check_script(list(tools.values()))
        self.assertIn("\nalso 'golangci-lint --version'", script)  # offered, never a `need`: setup goes on
        self.assertNotIn("need golangci-lint", script)

    def test_rust_coverage_tool_only_with_a_gate(self):
        ids = [t["id"] for t in repo_tools.tools_for([(PACKS["rust"], "")], {})]
        self.assertNotIn("cargo-llvm-cov", ids)
        tools = {t["id"]: t for t in repo_tools.tools_for([(PACKS["rust"], "")], {}, coverage=True)}
        self.assertEqual(tools["cargo-llvm-cov"]["for"], "make coverage")
        script = repo_tools.check_script(list(tools.values()))
        self.assertIn("\nalso 'cargo llvm-cov --version'", script)  # the subcommand is checked, not cargo alone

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
        for tool in (
            "sh",
            "grep",
            "awk",
            "head",
            "uname",
            "sed",
            "rm",
            "mkdir",
            "chmod",
            "mktemp",
        ):  # what the script runs; no program under test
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
        self.assertIn("Install or update them (make setup YES=1 installs the ones it can), then run make setup again.", done.stdout)

    def install_script(self):
        """A fake tool whose install command (the same on both systems) puts a program in ~/.local/bin."""
        out = '"$HOME/.local/bin/fake"'
        make = f'mkdir -p "$HOME/.local/bin" && printf "#!/bin/sh\\necho fake 3.1.0\\n" > {out} && chmod +x {out}'
        data = {"tools": {"fake": {"setup": {"macos": make, "linux": make}}}}
        tools = [{"id": "fake", "name": "Fake", "for": "setup", "check": ["fake", "--version"], "floor": ["3.0"], "install": "fake 3"}]
        self.script.write_text(repo_tools.check_script(tools, data=data))

    def test_offers_the_install_and_installs_after_yes(self):
        self.install_script()
        env = {"PATH": str(self.bin), "HOME": str(self.dir), "YES": "1"}
        done = subprocess.run([shutil.which("sh"), str(self.script)], capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("make setup can install them with:", done.stdout)
        self.assertIn("Installed. Open a new terminal", done.stdout)
        self.assertTrue((self.dir / ".local/bin/fake").exists())

    def test_installs_nothing_without_a_yes(self):
        self.install_script()
        done = self.run_script()  # no terminal and no YES: the answer is no
        self.assertEqual(done.returncode, 1)
        self.assertIn("make setup can install them with:", done.stdout)
        self.assertFalse((self.dir / ".local/bin/fake").exists())

    def test_a_download_is_checked_before_it_is_used(self):
        line = repo_tools.shell_line(
            {"archive": "https://example.invalid/sdk.tar.xz", "sha256": "b" * 64, "into": ".local/share/sdk", "links": ["sdk/bin/sdk"]},
            "linux",
        )
        self.assertIn('echo "' + "b" * 64 + '  $f" | sha256sum -c - && rm -rf "$HOME/.local/share/sdk"', line)
        self.assertIn('ln -sf "$HOME/.local/share/sdk"/sdk/bin/sdk "$HOME/.local/bin/"', line)
        self.assertNotRegex(line, r"\|\s*(ba)?sh\b")  # nothing downloaded is piped into a shell

    def test_passes_quietly_when_all_are_there(self):
        self.fake("go")
        self.fake("lefthook")
        self.fake("golangci-lint")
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
