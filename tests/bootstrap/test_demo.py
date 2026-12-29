"""The bootstrap demo (issue #14): the sample in examples/clinic/ and scripts/demo.py."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`,
# `git config` or `lefthook install` would then act on this repo (#42). tests/run.sh clears them too; this covers a
# test file run on its own. GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
EXAMPLE = ROOT / "examples" / "clinic"
sys.path.insert(0, str(SCRIPTS))

import demo  # noqa: E402
import generate  # noqa: E402

ALLOWED_TOP = {"project-profile.yaml", "docs"}  # SKILL.md Step 1.4


def files(base: Path) -> dict:
    return {p.relative_to(base).as_posix(): p.read_bytes() for p in sorted(base.rglob("*")) if p.is_file()}


def save(profile: Path, data: dict) -> None:
    """Write the profile as the skill must on every run: its leading comment (the demo marker) stays on top."""
    lines = profile.read_text(encoding="utf-8").splitlines(keepends=True)
    head = "".join(line for line in lines[: next(i for i, x in enumerate(lines) if not x.startswith("#"))])
    profile.write_text(head + yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")


def fake_plugin(base: Path, header: str) -> Path:
    """A plugin root with one example, `x`, whose profile starts with `header`."""
    (base / ".claude-plugin").mkdir(parents=True)
    (base / ".claude-plugin" / "plugin.json").write_text("{}")
    (base / "examples" / "x").mkdir(parents=True)
    (base / "examples" / "x" / "project-profile.yaml").write_text(header + "status: draft\nanswers: {}\n")
    return base


class DemoTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.here = Path(tmp.name).resolve()

    def run_demo(self, *args):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "demo.py"), "create", "--into", str(self.here), *args],
            capture_output=True,
            text=True,
            timeout=60,
        )

    def create(self):
        p = self.run_demo()
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)

    def run_engine(self, folder: Path, *args):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "questionnaire.py"), *args, "--profile", "project-profile.yaml"],
            capture_output=True,
            text=True,
            cwd=folder,
            timeout=60,
        )

    def test_the_sample_is_the_one_the_tests_use(self):
        self.assertEqual((EXAMPLE / "docs/requirements/prd.md").read_bytes(), (FIXTURES / "clinic-prd.md").read_bytes())
        self.assertEqual((EXAMPLE / "docs/estimation/estimate.md").read_bytes(), (FIXTURES / "clinic-estimate.md").read_bytes())

    def test_a_second_demo_never_touches_the_first(self):
        first = self.create()
        before = files(Path(first["folder"]))
        second = self.create()
        self.assertEqual(Path(first["folder"]).name, "buildstrata-demo")
        self.assertEqual(Path(second["folder"]).name, "buildstrata-demo-2")
        self.assertEqual(files(Path(first["folder"])), before)
        self.assertEqual(sorted(p.name for p in self.here.iterdir()), ["buildstrata-demo", "buildstrata-demo-2"])

    def test_the_profile_marks_itself_as_a_demo(self):
        folder = Path(self.create()["folder"])
        self.assertTrue((folder / "project-profile.yaml").read_text().startswith("# Buildstrata demo"))

    def test_the_demo_folder_is_a_valid_workspace(self):
        folder = Path(self.create()["folder"])
        self.assertEqual({p.name for p in folder.iterdir()}, ALLOWED_TOP)
        est = subprocess.run(
            [sys.executable, "-I", str(ROOT / "skills/estimate/scripts/estimate.py"), "check", "--dir", str(folder)],
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(est.returncode, 0, est.stdout + est.stderr)

    def test_the_demo_asks_its_open_questions_then_generates(self):
        """A questionnaire change that breaks the demo's prepared answers fails here."""
        made = self.create()
        folder = Path(made["folder"])
        self.assertEqual(made["asks"], ["A3", "B2", "C2", "C4", "C5", "C6"])
        picks = {"B2": "Multi-repo (FE, BE, mobile, infra)", "C2": "Next.js (React)"}
        asked = []
        profile = folder / "project-profile.yaml"
        for _ in range(10):  # each round is a resume: the engine reads only the saved profile
            out = json.loads(self.run_engine(folder, "next").stdout)
            if "screen" not in out:
                self.assertEqual(out, {"done": True})
                break
            data = yaml.safe_load((folder / "project-profile.yaml").read_text())
            for q in out["screen"]["questions"]:
                asked.append(q["id"])
                if q["id"] == "A3":
                    self.assertIn("quote", q)  # shown as a PRD pre-fill
                    data["answers"]["A3"]["confirmed"] = True
                else:
                    value = picks.get(q["id"], q["options"][0])  # C4-C6 follow C2: take the first fitting option
                    self.assertIn(value, q["options"])
                    data["answers"][q["id"]] = {"value": value, "source": "user"}
                    if q["asked_with"]:  # which apps the repo layout was chosen for (ADR 0046)
                        data["answers"][q["id"]]["asked_with"] = q["asked_with"]
            save(profile, data)
            self.assertTrue(profile.read_text().startswith("# Buildstrata demo"))  # still a demo when resumed
        self.assertEqual(sorted(asked), sorted(made["asks"]))  # a resume asks only what is still open
        ready = self.run_engine(folder, "check", "--ready")
        self.assertEqual(ready.returncode, 0, ready.stdout + ready.stderr)

        data = yaml.safe_load((folder / "project-profile.yaml").read_text())
        slug = "slotwise-demo"
        data["repos"] = [
            {"name": f"{slug}-api", "kind": "backend", "stack": "FastAPI", "path": f"{slug}-api"},
            {"name": f"{slug}-web", "kind": "web", "stack": "Next.js (React)", "path": f"{slug}-web"},
            {"name": f"{slug}-mobile", "kind": "mobile", "stack": "Flutter", "path": f"{slug}-mobile"},
            {"name": f"{slug}-infra", "kind": "infra", "stack": "Terraform", "path": f"{slug}-infra"},
        ]
        save(profile, data)
        dry = generate.generate(folder / "project-profile.yaml", folder, ROOT, dry_run=True)  # the Step 7.4 preview
        self.assertEqual(len(dry["repos"]), 4)
        data |= {"status": "approved", "approved_by": "Demo user", "approved_at": "2026-12-26T00:00:00Z"}
        data["project"] = {"name": "SlotWise (demo)", "slug": slug}
        save(profile, data)
        if not shutil.which("git"):
            self.skipTest("git is not installed")
        report = generate.generate(folder / "project-profile.yaml", folder, ROOT)
        self.assertEqual([r["name"] for r in report["repos"]], [r["name"] for r in data["repos"]])
        self.assertTrue((folder / f"{slug}-api" / "README.md").read_text().startswith("# SlotWise (demo)"))
        self.assertTrue(profile.read_text().startswith("# Buildstrata demo"))

    def test_a_failed_copy_leaves_no_folder(self):
        from unittest import mock

        def half_copy(src, dest, **kw):
            Path(dest).mkdir(exist_ok=True)
            (Path(dest) / "project-profile.yaml").write_text("partial")
            raise OSError("disk full")

        with mock.patch.object(demo.shutil, "copytree", side_effect=half_copy), self.assertRaises(OSError):
            demo.create(self.here, "clinic", ROOT)
        self.assertEqual(list(self.here.iterdir()), [])

    def test_runs_at_once_each_get_their_own_folder(self):
        from concurrent.futures import ThreadPoolExecutor

        with ThreadPoolExecutor(4) as pool:
            made = list(pool.map(lambda _: demo.create(self.here, "clinic", ROOT), range(4)))
        names = sorted(Path(m["folder"]).name for m in made)
        self.assertEqual(names, ["buildstrata-demo", "buildstrata-demo-2", "buildstrata-demo-3", "buildstrata-demo-4"])
        for m in made:
            self.assertEqual(files(Path(m["folder"])), files(Path(made[0]["folder"])))

    def test_a_file_or_symlink_in_the_way_is_skipped(self):
        (self.here / "buildstrata-demo").write_text("not a folder")
        (self.here / "buildstrata-demo-2").symlink_to(self.here / "elsewhere")
        self.assertEqual(Path(demo.create(self.here, "clinic", ROOT)["folder"]).name, "buildstrata-demo-3")
        self.assertFalse((self.here / "elsewhere").exists())

    def test_the_asks_line_tolerates_rewording_but_not_removal(self):
        with tempfile.TemporaryDirectory() as t:
            root = fake_plugin(Path(t), "# Buildstrata demo.\n# Prepared answers; the demo asks A3 and B2 itself.\n")
            self.assertEqual(demo.create(self.here, "x", root)["asks"], ["A3", "B2"])
        with tempfile.TemporaryDirectory() as t:
            root = fake_plugin(Path(t), "# Buildstrata demo: every answer is prepared.\n")
            with self.assertRaisesRegex(ValueError, "the demo asks"):
                demo.create(self.here, "x", root)
        self.assertEqual(sorted(p.name for p in self.here.iterdir()), ["buildstrata-demo"])  # the refused run made none

    def test_a_symlinked_example_or_a_root_that_is_no_plugin_is_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root = fake_plugin(Path(t), "")
            (root / "examples" / "linked").symlink_to(EXAMPLE)
            with self.assertRaisesRegex(ValueError, "symlink"):
                demo.create(self.here, "linked", root)
            (root / ".claude-plugin" / "plugin.json").unlink()
            with self.assertRaisesRegex(ValueError, "not a Buildstrata plugin"):
                demo.create(self.here, "clinic", root)
        self.assertEqual(list(self.here.iterdir()), [])

    def test_the_command_exits_2_and_writes_nothing_on_an_unknown_example(self):
        p = self.run_demo("--example", "nope")
        self.assertEqual(p.returncode, 2)
        self.assertIn("no example named 'nope'", p.stderr)
        self.assertEqual(p.stdout, "")
        self.assertEqual(list(self.here.iterdir()), [])

    def test_an_unknown_example_is_refused(self):
        with self.assertRaises(ValueError):
            demo.create(self.here, "../x", ROOT)
        with self.assertRaises(ValueError):
            demo.create(self.here, "nope", ROOT)
        self.assertEqual(list(self.here.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
