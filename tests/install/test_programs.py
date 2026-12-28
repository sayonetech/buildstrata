"""skills/install/scripts/programs.py: the project's programs, installed after one yes (ADR 0024)."""

import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "install" / "scripts"))
sys.path.insert(0, str(ROOT / "scripts"))
import programs  # noqa: E402
from build_install_set import PIPE_TO_SHELL  # noqa: E402

TOOLS = yaml.safe_load((ROOT / "data" / "repo-tools.yaml").read_text())["tools"]


class DataTest(unittest.TestCase):
    def test_no_download_is_piped_into_a_shell(self):
        # The same rule as plugin installs: a script is fetched from a pinned URL and checked against its hash.
        for tool, spec in TOOLS.items():
            for key, value in (spec.get("setup") or {}).items():
                if key in ("macos", "linux", "windows"):
                    with self.subTest(tool=tool, os=key):
                        if isinstance(value, dict):
                            self.assertTrue(value["script"].startswith("https://"))
                            self.assertRegex(value["sha256"], r"^[0-9a-f]{64}$")
                            self.assertNotRegex(value.get("then", ""), PIPE_TO_SHELL)
                        else:
                            self.assertNotRegex(value, PIPE_TO_SHELL)
                            self.assertNotIn("sudo", value)

    def test_docker_is_always_the_persons(self):
        setup = TOOLS["docker"]["setup"]
        self.assertFalse(any(k in setup for k in ("macos", "linux", "windows", "mise")))
        self.assertEqual(set(setup["person"]), {"macos", "linux", "windows"})


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        go = self.bin / "go"
        go.write_text("#!/bin/sh\necho 'go version go1.20.1 linux/amd64'\n")
        go.chmod(0o755)
        tools = {"tools": [{"id": "go", "floor": ["1.27.5"]}, {"id": "docker", "floor": []}, {"id": "evil", "floor": []}]}
        self.json = self.tmp / "tools.json"
        self.json.write_text(json.dumps(tools))
        env = {"PATH": str(self.bin), "HOME": str(self.tmp)}
        patcher = mock.patch.dict(os.environ, env, clear=False)
        patcher.start()
        self.addCleanup(patcher.stop)
        for name in ("HOME",):
            mock.patch.object(programs, name, self.tmp).start()
        self.addCleanup(mock.patch.stopall)
        mock.patch.object(programs, "EXTRA_PATH", []).start()

    def plan(self, mise=False, os_key="linux"):
        with mock.patch.object(programs, "os_key", return_value=os_key):
            return programs.plan(programs.wanted_from_json([self.json]), mise)

    def test_old_and_missing_programs_with_what_to_do(self):
        steps = {s["id"]: s for s in self.plan(os_key="macos")["steps"]}
        self.assertEqual(steps["go"]["status"], "old")
        self.assertEqual(steps["go"]["command"], "brew install go")
        self.assertIn("Docker Desktop", steps["docker"]["person"])  # never run for the person
        self.assertNotIn("evil", steps)  # a repo's tools.json names tools; what runs comes from our data only

    def test_names_an_older_copy_that_hides_what_mise_installed(self):
        """#105: mise installed Go 1.27.5, but the person's PATH finds an older go first; a new terminal alone would
        still run it."""
        shims = self.tmp / ".local" / "share" / "mise" / "shims"
        shims.mkdir(parents=True)
        new = shims / "go"
        new.write_text("#!/bin/sh\necho 'go version go1.27.5 linux/amd64'\n")
        new.chmod(0o755)
        lines = programs.hidden(programs.wanted_from_json([self.json]))
        self.assertEqual(len(lines), 1)
        self.assertIn(str(self.bin / "go"), lines[0])
        self.assertIn("1.20.1", lines[0])
        self.assertIn("mise/shims before it", lines[0])
        new.unlink()  # nothing newer anywhere: the plan's own list says what is missing, so no extra line
        self.assertEqual(programs.hidden(programs.wanted_from_json([self.json])), [])

    def node(self, folder, version):
        folder.mkdir(parents=True, exist_ok=True)
        exe = folder / "node"
        exe.write_text(f"#!/bin/sh\necho v{version}\n")
        exe.chmod(0o755)
        return str(folder)

    def test_a_newer_nvm_node_goes_before_an_older_one_on_path(self):
        """#98: Node 22 earlier on PATH hid the Node 26 that nvm installed; the plan and the generators saw only 22."""
        self.node(self.bin, "22.17.1")
        nvm = self.node(self.tmp / ".nvm/versions/node/v26.15.0/bin", "26.15.0")
        self.node(self.tmp / ".nvm/versions/node/v24.1.0/bin", "24.1.0")
        path = programs.search_path().split(os.pathsep)
        self.assertEqual(path[0], nvm)
        self.assertEqual(programs.node_version(programs.search_path()), (26, 15, 0))
        self.node(self.bin, "27.0.0")  # the person's own Node is the newest: their PATH order stays
        self.assertEqual(programs.search_path().split(os.pathsep)[0], str(self.bin))

    def test_mise_shims_go_before_an_older_tool_on_path(self):
        """#102: the Java 25 that the programs step installed with mise was hidden by macOS's Java 21 on PATH."""
        self.assertNotIn(".local/share/mise/shims", programs.search_path())  # no mise yet: PATH as it is
        shims = self.tmp / ".local/share/mise/shims"
        shims.mkdir(parents=True)
        self.assertNotIn(str(shims), programs.search_path().split(os.pathsep)[:1])  # empty folder: nothing installed
        (shims / "java").write_text("#!/bin/sh\n")
        path = programs.search_path().split(os.pathsep)
        self.assertEqual(path[0], str(shims))
        self.assertEqual(path.count(str(shims)), 1)

    def test_versions_and_installs_run_from_an_empty_folder(self):
        """With mise's shims first and MISE_YES set, a tool run inside a repo could trust that repo's mise.toml."""
        seen = []

        def record(args, **k):
            seen.append(k.get("cwd"))
            return programs.subprocess.CompletedProcess(args, 0, stdout="v22.17.1\n")

        self.node(self.bin, "22.17.1")
        with mock.patch.object(programs.subprocess, "run", record):
            programs.node_version(str(self.bin))
            programs.run_one("echo hi", {}, windows=False)
        self.assertEqual(len(seen), 2)
        for cwd in seen:
            self.assertTrue(cwd and Path(cwd) != Path.cwd(), seen)

    def test_a_person_step_where_only_sudo_would_do(self):
        steps = {s["id"]: s for s in self.plan(os_key="linux")["steps"]}
        self.assertNotIn("command", steps["go"])
        self.assertIn("sudo", steps["go"]["person"])

    def test_mise_is_the_one_path_when_chosen(self):
        p = self.plan(mise=True)
        self.assertEqual({s["id"]: s.get("command") for s in p["steps"]}["go"], "mise use -g go@1.27.5")
        self.assertEqual(p["install_mise"]["sha256"], programs.MISE_SCRIPT["sha256"])  # mise first, checked too

    def test_commands_print_lines_and_install_nothing(self):
        out = io.StringIO()
        with (
            mock.patch.object(programs, "os_key", return_value="macos"),
            mock.patch("sys.stdout", out),
            mock.patch.object(programs, "run_one") as run,
        ):
            self.assertEqual(programs.main(["--tools-json", str(self.json), "--commands"]), 1)
        run.assert_not_called()
        self.assertIn("brew install go", out.getvalue())
        self.assertIn("# yours:", out.getvalue())

    def test_install_needs_yes(self):
        with mock.patch("sys.stderr", io.StringIO()):
            self.assertEqual(programs.main(["--tools-json", str(self.json), "--install"]), 2)


class ScriptTest(unittest.TestCase):
    def test_a_command_to_paste_checks_the_hash_before_running(self):
        cmd = {"script": "https://example.invalid/v1/install.sh", "sha256": "a" * 64, "env": {"X": "1"}, "then": "nvm use"}
        line = programs.runnable(cmd, "linux")
        self.assertNotRegex(line, PIPE_TO_SHELL)
        self.assertIn('echo "' + "a" * 64 + '  $f" | sha256sum -c - && X=1 sh "$f"', line)
        self.assertTrue(line.endswith("&& nvm use"))
        self.assertIn("shasum -a 256 -c", programs.runnable(cmd, "macos"))
        self.assertEqual(programs.runnable("brew install go", "macos"), "brew install go")

    def test_a_changed_script_is_not_run(self):
        cmd = {"script": "https://example.invalid/install.sh", "sha256": "0" * 64}
        body = io.BytesIO(b"echo pwned > /tmp/should-not-exist\n")
        with (
            mock.patch("urllib.request.urlopen", return_value=body),
            mock.patch("subprocess.run") as run,
            mock.patch("sys.stderr", io.StringIO()),
        ):
            self.assertEqual(programs.run_one(cmd, dict(os.environ), windows=False), 1)
        run.assert_not_called()

    def test_a_checked_script_runs_with_its_env_then_its_follow_up(self):
        body = b"true\n"
        import hashlib

        cmd = {"script": "https://example.invalid/i.sh", "sha256": hashlib.sha256(body).hexdigest(), "env": {"X": "1"}, "then": "true"}
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(body)), mock.patch("subprocess.run") as run:
            run.return_value.returncode = 0
            self.assertEqual(programs.run_one(cmd, {"PATH": "/usr/bin"}, windows=False), 0)
        first, second = run.call_args_list
        self.assertEqual(first.kwargs["env"]["X"], "1")
        self.assertEqual(second.args[0], ["sh", "-c", "true"])


if __name__ == "__main__":
    unittest.main()
