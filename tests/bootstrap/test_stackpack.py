"""Tests for stackpack.py: the plan, and running a pack's generator only after consent. All offline."""

import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SCRIPT = SCRIPTS / "stackpack.py"
sys.path.insert(0, str(SCRIPTS))

import generate  # noqa: E402

MARKER = ".buildstrata/stack.json"


def tree(base: Path) -> dict:
    return {
        p.relative_to(base).as_posix(): p.read_bytes()
        for p in sorted(base.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(base).parts
    }


@unittest.skipUnless(shutil.which("git") and shutil.which("python3"), "git or python3 is not installed")
class StackPackTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.ws, self.root, self.tmpdir = base / "ws", base / "plugin", base / "tmp"
        self.ws.mkdir()
        self.tmpdir.mkdir()
        # a plugin root with the real questions and defaults, and only the fake pack
        for name in ("data", "defaults"):
            shutil.copytree(ROOT / name, self.root / name)
        self.pack_dir = self.root / "stack-packs" / "fake"
        shutil.copytree(FIXTURES / "packs" / "fake", self.pack_dir)
        self.edit_pack(lambda p: p["create"]["run"][0].__setitem__(2, str(self.pack_dir / "fake_gen.py")))
        self.profile = self.ws / "project-profile.yaml"
        data = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        data["answers"]["D2"]["value"] = "Django"
        data["repos"][0]["stack"] = "Django"
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))

    # helpers
    def edit_pack(self, fn):
        path = self.pack_dir / "pack.yaml"
        data = yaml.safe_load(path.read_text())
        fn(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False))

    def mode(self, value):
        (self.pack_dir / "mode").write_text(value)

    def generate(self, repos=None):
        if repos:
            data = yaml.safe_load(self.profile.read_text())
            data["repos"] = repos
            self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        generate.generate(self.profile, self.ws, self.root, FIXTURES / "templates-mini")
        return self.ws / "slotwise-api"

    def cli(self, *args):
        argv = [sys.executable, "-I", str(SCRIPT), args[0], "--profile", str(self.profile), "--out", str(self.ws)]
        argv += ["--root", str(self.root), *args[1:]]
        env = {**os.environ, "TMPDIR": str(self.tmpdir)}
        return subprocess.run(argv, capture_output=True, text=True, env=env, check=False)

    def run_repo(self, name="slotwise-api", *extra):
        return self.cli("run", "--repo", name, "--yes", *extra)

    def plan(self):
        done = self.cli("plan")
        self.assertEqual(done.returncode, 0, done.stderr)
        return {(e["name"], e["prefix"]): e for e in json.loads(done.stdout)["repos"]}

    # tests
    def test_plan_lists_pack_and_commands(self):
        repo = self.generate()
        before = tree(repo)
        plan = self.plan()
        entry = plan["slotwise-api", ""]
        self.assertEqual((entry["pack"], entry["status"], entry["path"]), ("fake", "ready", "slotwise-api"))
        self.assertTrue(entry["toolchain_ok"])
        self.assertEqual(entry["missing"], [])
        gen = self.pack_dir / "fake_gen.py"
        self.assertEqual(entry["commands"], [f"python3 -I {gen} fake-gen==1.0 slotwise-api", "python3 -I -c pass"])
        web = plan["slotwise-web", ""]
        self.assertEqual((web["pack"], web["status"], web["commands"]), (None, "no-pack", []))
        self.assertEqual(tree(repo), before)

    def test_name_is_made_safe(self):
        self.generate([{"name": "api", "kind": "backend", "stack": "Django", "path": "My_Api.v2"}])
        self.assertTrue(self.plan()["api", ""]["commands"][0].endswith(" my-api-v2"))

    def test_template_and_none_packs_are_not_run(self):
        self.generate()
        for kind in ("template", "none"):
            with self.subTest(kind):
                self.edit_pack(lambda p, kind=kind: p.update(create={"kind": kind}))
                self.assertEqual(self.plan()["slotwise-api", ""]["status"], kind)
                done = self.run_repo()
                self.assertEqual(done.returncode, 0, done.stderr)
                self.assertEqual(json.loads(done.stdout)["parts"], [])

    def test_run_needs_yes(self):
        repo = self.generate()
        before = tree(repo)
        done = self.cli("run", "--repo", "slotwise-api")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("--yes", done.stderr)
        self.assertEqual(tree(repo), before)

    def test_missing_toolchain(self):
        repo = self.generate()
        self.edit_pack(lambda p: p["toolchain"].update(check=["no-such-binary-bs", "--version"]))
        before = tree(repo)
        entry = self.plan()["slotwise-api", ""]
        self.assertEqual((entry["status"], entry["toolchain_ok"]), ("toolchain-missing", False))
        self.assertIn("no-such-binary-bs", entry["missing"][0])
        done = self.run_repo()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("no-such-binary-bs", done.stderr)
        self.assertEqual(tree(repo), before)

    def test_missing_generator_tool_and_old_version(self):
        self.generate()
        self.edit_pack(lambda p: p["create"].update(after=[["env", "A=1", "no-such-tool-bs", "x"]]))
        self.edit_pack(lambda p: p["toolchain"].update(floor=["99.0"]))
        missing = " / ".join(self.plan()["slotwise-api", ""]["missing"])
        self.assertIn("no-such-tool-bs", missing)
        self.assertIn("99.0", missing)

    def test_generator_failure_copies_nothing(self):
        repo = self.generate()
        before = tree(repo)
        for mode, text in (("fail", "exit code 1"), ("nothing", "slotwise-api")):
            with self.subTest(mode):
                self.mode(mode)
                done = self.run_repo()
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIn("fake_gen.py", done.stderr)
                self.assertIn(text, done.stderr)
                self.assertEqual(tree(repo), before)
                self.assertFalse((repo / MARKER).exists())
                self.assertEqual(list(self.tmpdir.iterdir()), [])

    def test_failing_after_command_copies_nothing(self):
        repo = self.generate()
        (self.pack_dir / "seven.py").write_text("raise SystemExit(7)\n")
        self.edit_pack(lambda p: p["create"].update(after=[["python3", "-I", str(self.pack_dir / "seven.py")]]))
        before = tree(repo)
        done = self.run_repo()
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("exit code 7", done.stderr)
        self.assertEqual(tree(repo), before)

    def test_ours_wins_and_drop(self):
        repo = self.generate()
        readme = (repo / "README.md").read_bytes()
        done = self.run_repo()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((repo / "README.md").read_bytes(), readme)
        self.assertEqual((repo / "src/app.py").read_text(), "generated src/app.py\n")
        for gone in ("AGENTS.md", "node_modules", "app/__pycache__", "link", "linked_dir", ".git/hooks/pre-commit"):
            self.assertFalse(os.path.lexists(repo / gone), gone)
        marker = json.loads((repo / MARKER).read_text())
        self.assertEqual(set(marker), {"pack", "run", "after", "copied", "dropped", "date"})
        self.assertEqual(marker["pack"], "fake")
        self.assertEqual(marker["date"], datetime.date.today().isoformat())
        self.assertEqual(marker["run"][0][-1], "slotwise-api")
        self.assertEqual(marker["copied"], ["gradlew", "src/app.py"])
        self.assertEqual(
            sorted(marker["dropped"]),
            [".buildstrata/stack.json", ".git/", "AGENTS.md", "README.md", "app/__pycache__/x.pyc", "link", "linked_dir",
             "node_modules/x"],
        )  # fmt: skip
        self.assertTrue(os.access(repo / "gradlew", os.X_OK))
        self.assertEqual(json.loads(done.stdout), {"repo": "slotwise-api", "parts": [{"prefix": "", **marker}]})

    def test_never_writes_through_a_symlink(self):
        repo = self.generate()
        outside = self.ws / "outside"
        outside.mkdir()
        (repo / "src").symlink_to(outside)
        done = self.run_repo()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertIn("src/app.py", json.loads((repo / MARKER).read_text())["dropped"])

    def test_symlinked_marker_folder_is_refused(self):
        repo = self.generate()
        outside = self.ws / "outside"
        outside.mkdir()
        shutil.rmtree(repo / ".buildstrata")
        (repo / ".buildstrata").symlink_to(outside)
        done = self.run_repo()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((repo / "src").exists())

    def test_second_run_is_noop(self):
        repo = self.generate()
        self.assertEqual(self.run_repo().returncode, 0)
        after_first = tree(repo)
        self.mode("fail")  # it must not even start
        done = self.run_repo()
        self.assertEqual(done.returncode, 3, done.stderr)
        self.assertEqual(tree(repo), after_first)
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "done")

    def test_monorepo_prefix(self):
        self.generate([{"name": "slotwise", "kind": "apps", "stack": "Django + Next.js (React) + Flutter", "path": "slotwise"}])
        plan = self.plan()
        self.assertEqual(plan["slotwise", "apps/backend/"]["status"], "ready")
        self.assertEqual(plan["slotwise", "apps/web/"]["status"], "no-pack")
        self.assertTrue(plan["slotwise", "apps/backend/"]["commands"][0].endswith(" backend"))
        done = self.run_repo("slotwise")
        self.assertEqual(done.returncode, 0, done.stderr)
        repo = self.ws / "slotwise"
        self.assertTrue((repo / "apps/backend/src/app.py").is_file())
        self.assertTrue((repo / "apps/backend" / MARKER).is_file())
        self.assertFalse((repo / "src").exists())
        self.assertFalse((repo / MARKER).exists())

    def test_temp_dir_removed(self):
        self.generate()
        self.assertEqual(self.run_repo().returncode, 0)
        self.assertEqual(list(self.tmpdir.iterdir()), [])

    def test_refusals_run_nothing(self):
        done = self.run_repo()  # not generated yet
        self.assertEqual(done.returncode, 2, done.stderr)
        self.generate()
        done = self.run_repo("nope")
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("nope", done.stderr)
        data = yaml.safe_load(self.profile.read_text())
        data["status"] = "draft"
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        done = self.run_repo()
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("status", done.stderr)
        self.assertEqual(list(self.tmpdir.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
