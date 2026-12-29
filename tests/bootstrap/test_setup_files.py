"""Tests for skills/bootstrap/scripts/setup_files.py: one setup command on every system (ADR 0027, #84).

mise.toml's tasks run the same commands as the Makefile, its tools are the versions check-tools.sh installs, and
the launchers are the ones the pinned mise generates."""

import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import repo_tools  # noqa: E402
import run_local  # noqa: E402
import setup_files  # noqa: E402
from packs import command, load_packs  # noqa: E402

PACKS = load_packs(ROOT / "stack-packs")
DATA = repo_tools.load()


def answers(**over):
    base = {"I9": "Lefthook", "F16": "Seed command for local and staging; staging has no real personal data (anonymised copies only)"}
    base.update(over)
    return {k: {"value": v} for k, v in base.items()}


def toml(served, ans=None):
    ans = ans or answers()
    tools = repo_tools.tools_for(served, ans, DATA)
    return tomllib.loads(setup_files.mise_toml("demo", served, ans, tools, DATA)), tools


class OneAppTest(unittest.TestCase):
    def test_every_pack_command_is_a_task_with_the_makefile_command(self):
        for pack_id, pack in sorted(PACKS.items()):
            with self.subTest(pack=pack_id):
                doc, _ = toml([(pack, "")])
                tasks = doc.get("tasks", {})
                for name in run_local.app_commands(pack, answers()):
                    self.assertIn(name, tasks)
                    # the Makefile's line is `{{pack.<name>}}`, which is packs.command(): the same text
                    self.assertEqual(tasks[name]["run"], command(pack, name))

    def test_tools_are_the_versions_check_tools_installs(self):
        for pack_id, pack in sorted(PACKS.items()):
            with self.subTest(pack=pack_id):
                doc, tools = toml([(pack, "")])
                for t in tools:
                    cmd, _ = repo_tools.setup_command(t["id"], t["floor"], "linux", True, DATA)
                    if isinstance(cmd, str) and cmd.startswith("mise use -g "):
                        name, _, version = cmd[len("mise use -g ") :].partition("@")
                        self.assertEqual(doc["tools"][name], version)

    def test_coverage_runs_without_make_too(self):
        """#105: the README says every command runs with bin/mise run too; coverage was a make target only."""
        served = [(PACKS["flutter"], "")]
        doc = tomllib.loads(setup_files.mise_toml("demo", served, answers(), [], DATA, coverage=True))
        run = doc["tasks"]["coverage"]["run"]
        self.assertEqual(run[0], "flutter test --coverage")
        self.assertEqual(run[1], "python3 -I scripts/check-coverage.py")
        without = tomllib.loads(setup_files.mise_toml("demo", served, answers(), [], DATA))
        self.assertNotIn("coverage", without["tasks"])  # no gate, no make coverage, no task

    def test_node_is_the_version_ci_and_the_image_use(self):
        """#102: mise.toml pinned Node 24 while CI, .tool-versions and the Dockerfile used 22."""
        for pack_id, pack in sorted(PACKS.items()):
            if pack["toolchain"]["name"] != "node-pnpm":
                continue
            with self.subTest(pack=pack_id):
                doc, _ = toml([(pack, "")])
                major = pack["toolchain"]["floor"][0].split(".")[0]
                self.assertEqual(doc["tools"]["node"], pack["toolchain"]["floor"][0])  # data/repo-tools.yaml's pin
                if pack.get("compose", {}).get("image", "").startswith("node:"):
                    self.assertTrue(pack["compose"]["image"].startswith(f"node:{major}-"), pack["compose"]["image"])

    def test_setup_installs_creates_env_hooks_then_checks(self):
        doc, _ = toml([(PACKS["fastapi"], "")])
        run = doc["tasks"]["setup"]["run"]
        self.assertIn("uv sync", run[0])
        self.assertTrue(any("cp .env.example .env" in c for c in run))
        self.assertTrue(any("[ -f .env ]" in c for c in run), "an existing .env is never overwritten")
        self.assertIn("lefthook install", run)
        self.assertEqual(run[-1], "sh scripts/check-tools.sh")
        win = doc["tasks"]["setup"]["run_windows"]
        self.assertTrue(any('if not exist ".env"' in c for c in win))

    def test_no_git_hooks_without_lefthook(self):
        doc, _ = toml([(PACKS["fastapi"], "")], answers(I9="None"))
        self.assertNotIn("lefthook install", doc["tasks"]["setup"]["run"])

    def test_windows_runs_wrappers_through_their_cmd_form(self):
        doc, _ = toml([(PACKS["spring-boot"], "")])
        self.assertTrue(doc["tasks"]["test"]["run_windows"].startswith("mvnw.cmd "))
        doc, _ = toml([(PACKS["rails"], "")])
        self.assertEqual(doc["tasks"]["test"]["run_windows"], "ruby bin/rails test")
        doc, _ = toml([(PACKS["fastapi"], "")])
        self.assertNotIn("run_windows", doc["tasks"]["test"])


class AppsRepoTest(unittest.TestCase):
    SERVED = [(PACKS["django"], "apps/backend/"), (PACKS["react-vite"], "apps/web/")]

    def test_each_app_runs_in_its_folder_and_repo_wide_tasks_run_them_all(self):
        doc, _ = toml(self.SERVED)
        tasks = doc["tasks"]
        self.assertEqual(tasks["backend:test"]["dir"], "apps/backend")
        self.assertIn(
            f"then {command(PACKS['django'], 'test')}; else echo", tasks["backend:test"]["run"]
        )  # skipped until the app exists (#122)
        self.assertEqual(tasks["web:test"]["dir"], "apps/web")
        self.assertEqual(sorted(tasks["test"]["depends"]), ["backend:test", "web:test"])
        self.assertEqual(sorted(tasks["dev"]["depends"]), ["backend:dev", "web:dev"])  # mise runs them at once

    def test_setup_installs_each_app_only_once_it_exists(self):
        doc, _ = toml(self.SERVED)
        run = doc["tasks"]["setup"]["run"]
        self.assertTrue(any(c.startswith("if [ -f apps/backend/pyproject.toml ]") for c in run))
        self.assertTrue(any(c.startswith("if [ -f apps/web/package.json ]") for c in run))
        self.assertTrue(any("apps/web/.env.example apps/web/.env" in c for c in run))


class LauncherTest(unittest.TestCase):
    def test_launchers_are_for_the_pinned_mise(self):
        launcher = (setup_files.LAUNCHERS / "mise").read_text(encoding="utf-8")
        self.assertIn(f'mise_version="${{MISE_VERSION:-{setup_files.MISE_VERSION}}}"', launcher)
        cmd = (setup_files.LAUNCHERS / "mise.cmd").read_text(encoding="utf-8")
        self.assertIn(setup_files.MISE_VERSION, cmd)
        pin = (ROOT / "scripts" / "pin-mise-launcher.sh").read_text(encoding="utf-8")
        self.assertIn(f"version={setup_files.MISE_VERSION}\n", pin)
        # install puts the same mise on a machine (skills/install/scripts/programs.py)
        sys.path.insert(0, str(ROOT / "skills" / "install" / "scripts"))
        import programs  # noqa: PLC0415

        script = programs.MISE_SCRIPT
        self.assertEqual(script["env"]["MISE_VERSION"], f"v{setup_files.MISE_VERSION}")
        self.assertIn(f"/download/v{setup_files.MISE_VERSION}/install.sh", script["script"])
        self.assertRegex(script["sha256"], r"^[0-9a-f]{64}$")

    def test_launchers_check_the_download(self):
        launcher = (setup_files.LAUNCHERS / "mise").read_text(encoding="utf-8")
        self.assertRegex(launcher, r"sha256sum|shasum -a 256")
        self.assertIn("checksum", (setup_files.LAUNCHERS / "mise.cmd").read_text(encoding="utf-8").lower())

    def test_setup_scripts_parse_and_never_pipe_a_download_into_a_shell(self):
        self.assertEqual(subprocess.run(["sh", "-n"], input=setup_files.SETUP_SH, text=True).returncode, 0)
        for text in (setup_files.SETUP_SH, setup_files.SETUP_CMD):
            self.assertNotRegex(text, r"\|\s*(ba)?sh\b")
            self.assertNotIn("curl", text)
        self.assertIn('call "%~dp0bin\\mise.cmd" run setup', setup_files.SETUP_CMD)

    def test_generated_repo_has_the_files_with_their_modes(self):
        files = dict((p, (c, m)) for p, c, m in setup_files.files("demo", [(PACKS["go"], "")], answers(), []))
        self.assertEqual(files["setup"][1], 0o755)
        self.assertEqual(files["bin/mise"][1], 0o755)
        self.assertEqual(files["setup.cmd"][1], 0o644)
        tomllib.loads(files["mise.toml"][0])

    def test_gitattributes_keeps_each_launchers_line_endings(self):
        text = (ROOT / "templates" / "common" / ".gitattributes.tmpl").read_text(encoding="utf-8")
        for line in ("setup text eol=lf", "bin/mise text eol=lf", "*.cmd text eol=crlf", "*.bat text eol=crlf"):
            self.assertIn(line, text.splitlines())
        self.assertNotRegex(text, r"\{\w+,\w+\}", "gitattributes patterns have no brace expansion")


class RunsTest(unittest.TestCase):
    """mise itself reads the generated file: only when a mise is on PATH (CI installs one)."""

    def test_mise_lists_the_tasks(self):
        mise = os.environ.get("MISE_BIN") or shutil_which("mise")
        if not mise:
            self.skipTest("no mise on PATH")
        with tempfile.TemporaryDirectory() as d:
            doc_text = setup_files.mise_toml("demo", [(PACKS["fastapi"], "")], answers(), [], DATA)
            Path(d, "mise.toml").write_text(doc_text, encoding="utf-8")
            env = {**os.environ, "MISE_TRUSTED_CONFIG_PATHS": d, "HOME": d}
            out = subprocess.run([mise, "tasks", "ls"], cwd=d, env=env, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            for name in ("setup", "test", "lint", "dev"):
                self.assertRegex(out.stdout, rf"(?m)^{re.escape(name)}\b")


def shutil_which(name):
    import shutil

    return shutil.which(name)


if __name__ == "__main__":
    unittest.main()
