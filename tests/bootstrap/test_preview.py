"""generate.py --dry-run and preview.py: what approval would do, shown before it, with nothing written (issue #15)."""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import yaml

# Run from a git hook, git exports GIT_DIR, GIT_INDEX_FILE and more, pointing at this repo; a test's own `git init`,
# `git config` or `lefthook install` would then act on this repo (#42). tests/run.sh clears them too; this covers a
# test file run on its own. GIT_EXEC_PATH is kept: git needs it to find its own programs.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "skills" / "bootstrap" / "scripts"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(SCRIPTS))

import generate  # noqa: E402
import preview  # noqa: E402

MINI = FIXTURES / "templates-mini"
HAVE_GIT = shutil.which("git") is not None


def snapshot(base: Path) -> dict:
    return {p.relative_to(base).as_posix(): (p.read_bytes() if p.is_file() else None) for p in sorted(base.rglob("*"))}


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class DryRunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.ws = Path(tmp.name) / "ws"
        (self.ws / "docs" / "requirements").mkdir(parents=True)
        shutil.copy(FIXTURES / "clinic-prd.md", self.ws / "docs" / "requirements" / "clinic-prd.md")
        self.profile = self.ws / "project-profile.yaml"
        shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)

    def gen(self, dry_run=False):
        return generate.generate(self.profile, self.ws, ROOT, MINI, dry_run=dry_run)

    def set_status(self, status):
        data = yaml.safe_load(self.profile.read_text())
        data["status"] = status
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))

    def make_real_draft(self):
        """A draft as Step 7 has it: no approval fields and no `project` yet (both are written at approval)."""
        data = yaml.safe_load(self.profile.read_text())
        data["status"] = "draft"
        for key in ("project", "approved_by", "approved_at"):
            data.pop(key, None)
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))

    @staticmethod
    def files(report):
        return {r["name"]: {k: sorted(r[k]) for k in ("written", "kept", "new", "skipped", "stale")} for r in report["repos"]}

    def test_a_dry_run_writes_nothing(self):
        before = snapshot(self.ws)
        report = self.gen(dry_run=True)
        self.assertEqual(snapshot(self.ws), before)  # no folder, no git init, no .gitignore, no manifest
        self.assertTrue(report["dry_run"])
        self.assertIn("/slotwise-api/", report["gitignore"])

    def test_a_dry_run_reports_what_the_real_run_writes(self):
        dry = self.gen(dry_run=True)
        real = self.gen()
        self.assertEqual(self.files(dry), self.files(real))
        self.assertEqual(dry["prose"], real["prose"])

    def test_a_rerun_preview_names_the_edited_file(self):
        self.gen()
        readme = self.ws / "slotwise-api" / "README.md"
        readme.write_text(readme.read_text() + "\nA line a person added.\n")
        before = snapshot(self.ws)
        dry = self.gen(dry_run=True)
        self.assertEqual(snapshot(self.ws), before)  # no .buildstrata-new copy either
        self.assertFalse((self.ws / "slotwise-api" / "README.md.buildstrata-new").exists())
        real = self.gen()
        self.assertEqual(self.files(dry), self.files(real))
        self.assertIn("README.md", self.files(dry)["slotwise-api"]["kept"])

    def test_a_ready_draft_is_enough_for_a_dry_run_only(self):
        self.set_status("draft")
        self.gen(dry_run=True)
        with self.assertRaises(generate.GenerateError) as cm:
            self.gen()
        self.assertIn("status", str(cm.exception))

    def test_a_real_draft_without_project_can_be_previewed(self):
        approved = self.gen(dry_run=True)
        self.make_real_draft()
        draft = self.gen(dry_run=True)  # project derived from A1 ("SlotWise" -> slotwise), as approval will
        self.assertEqual(self.files(draft), self.files(approved))
        self.assertNotIn("project:", self.profile.read_text())  # the draft on disk is not touched

    def test_a_real_draft_previews_with_the_real_templates(self):
        self.make_real_draft()  # the ADR templates print the approval date, which a draft does not have yet
        report = generate.generate(self.profile, self.ws, ROOT, dry_run=True)
        self.assertEqual(len(report["repos"]), 4)
        self.assertNotIn("approved_at", self.profile.read_text())

    def test_a_draft_with_null_approval_fields_can_be_previewed(self):
        """#131: profile.md shows a draft with `approved_at: null`, which must preview like one without the key."""
        self.make_real_draft()
        without = generate.generate(self.profile, self.ws, ROOT, dry_run=True)
        shown = (ROOT / "skills/bootstrap/references/profile.md").read_text().split("```yaml\n", 1)[1].split("answers:", 1)[0]
        fields = {k: v for k, v in yaml.safe_load(shown).items() if k != "project"}
        self.assertEqual(fields, {"status": "draft", "approved_by": None, "approved_at": None})
        data = yaml.safe_load(self.profile.read_text())
        self.profile.write_text(yaml.safe_dump({**data, **fields}, sort_keys=False))
        report = generate.generate(self.profile, self.ws, ROOT, dry_run=True)
        self.assertEqual(self.files(report), self.files(without))

    def test_a_project_name_with_no_latin_letters_can_be_previewed(self):
        self.make_real_draft()
        data = yaml.safe_load(self.profile.read_text())
        data["answers"]["A1"]["value"] = "予約"
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
        report = self.gen(dry_run=True)  # the slug is asked at approval; the preview uses a stand-in
        self.assertTrue(report["repos"])

    def test_slugs_follow_the_approval_rule(self):
        # the examples are read from references/profile.md, so the written rule and the code cannot drift apart
        doc = (ROOT / "skills/bootstrap/references/profile.md").read_text()
        examples = re.findall(r'"([^"]+)" gives `([a-z0-9-]+)`', doc)
        self.assertGreaterEqual(len(examples), 2, "profile.md no longer gives slug examples")
        for name, slug in [*examples, ("Øresund Straße", "oresund-strasse"), ("予約", "")]:
            with self.subTest(name=name):
                self.assertEqual(generate.slug_of(name), slug)

    def test_a_dry_run_lists_unchanged_files_and_leaves_an_offered_copy_alone(self):
        self.gen()
        readme = self.ws / "slotwise-api" / "README.md"
        readme.write_text(readme.read_text() + "\nEdited.\n")
        self.gen()  # the real run offers README.md.buildstrata-new beside the edited file
        offered = self.ws / "slotwise-api" / "README.md.buildstrata-new"
        self.assertTrue(offered.exists())
        offered_bytes = offered.read_bytes()
        api = next(r for r in self.gen(dry_run=True)["repos"] if r["name"] == "slotwise-api")
        self.assertNotIn("README.md", api["unchanged"])
        self.assertIn("Makefile", api["unchanged"])
        self.assertEqual(offered.read_bytes(), offered_bytes)

    def test_preview_rejects_a_report_that_is_not_a_dry_run(self):
        with mock.patch.object(preview, "generate", lambda *a, **k: {"repos": []}):
            part = preview.repos_part(self.profile, self.ws, ROOT)
        self.assertIn("error", part)

    def test_preview_json(self):
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": [], "skipped": [], "manual": [], "failed": []}):
            code, out = self.run_preview("--json")
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(set(data), {"repos", "commands", "machine", "project"})
        self.assertNotIn("error", data["repos"])

    def test_a_malformed_a1_is_reported_not_a_crash(self):
        self.make_real_draft()
        data = yaml.safe_load(self.profile.read_text())
        data["answers"]["A1"] = "SlotWise"  # not a mapping
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        with self.assertRaises(generate.GenerateError) as cm:
            self.gen(dry_run=True)
        self.assertTrue(any("A1" in p for p in cm.exception.problems), cm.exception.problems)

    def test_a_repo_path_that_is_a_file_fails_dry_and_real_alike(self):
        (self.ws / "slotwise-api").write_text("not a folder\n")
        before = snapshot(self.ws)
        for dry in (True, False):
            with self.subTest(dry_run=dry), self.assertRaises(generate.GenerateError) as cm:
                self.gen(dry_run=dry)
            self.assertTrue(any("slotwise-api" in p and "file" in p for p in cm.exception.problems), cm.exception.problems)
        self.assertEqual(snapshot(self.ws), before)  # the real run stops before writing .gitignore

    def test_a_draft_that_is_not_ready_is_refused_even_dry(self):
        data = yaml.safe_load(self.profile.read_text())
        data["status"] = "draft"
        data["answers"]["A3"]["confirmed"] = False  # an unconfirmed PRD pre-fill
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        with self.assertRaises(generate.GenerateError) as cm:
            self.gen(dry_run=True)
        self.assertTrue(any("A3" in p for p in cm.exception.problems), cm.exception.problems)

    # ---- preview.py ----

    def run_preview(self, *extra):
        out = io.StringIO()
        self.saw_programs = mock.Mock()  # the real one changes this process's PATH
        with (
            redirect_stdout(out),
            mock.patch.object(preview, "generate", lambda *a, **k: generate.generate(a[0], a[1], a[2], MINI, **k)),
            mock.patch.object(preview, "_see_installed_programs", self.saw_programs),
        ):
            code = preview.main(["--profile", str(self.profile), "--out", str(self.ws), "--root", str(ROOT), *extra])
        return code, out.getvalue()

    def test_preview_searches_the_programs_where_the_plan_does(self):
        """#103: the preview saw only the older Node on PATH and said the web app could not be generated, while the
        plan, which also looks in the install folders, said ready a minute later."""
        self.make_real_draft()
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": [], "skipped": [], "manual": [], "failed": []}):
            self.run_preview()
        self.saw_programs.assert_called_once_with()

    def test_preview_writes_nothing_and_fits_one_screen(self):
        self.make_real_draft()
        before = snapshot(self.ws)
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": ["x@y"], "skipped": [], "manual": [], "failed": []}):
            code, out = self.run_preview()
        self.assertEqual(code, 0, out)
        self.assertEqual(snapshot(self.ws), before)
        self.assertIn("slotwise-api", out)
        self.assertIn("Would install on this machine (1): x@y", out)
        # #152 point 3: the total is what the install step installs, the repos' project-only items included
        into_repos = sum(len(n) for n in preview.project_part(self.profile)["repos"].values())
        self.assertIn(f"The install step would install {1 + into_repos}: 1 on this machine, {into_repos} into the repos", out)
        self.assertLessEqual(len(out.splitlines()), 25, out)

    def test_preview_names_plugins_synced_from_the_claude_account(self):
        # review of #77: install's `synced` key (ADR 0020) reaches the preview, and an older report without it is fine
        m = {"would_install": [], "skipped": [], "synced": ["superpowers@claude-plugins-official"], "manual": [], "failed": []}
        self.assertIn(
            "  Synced from your Claude account, not installed again: superpowers@claude-plugins-official", preview.machine_text(m)
        )
        self.assertFalse(any("Synced" in line for line in preview.machine_text({**m, "synced": []})))
        del m["synced"]
        self.assertFalse(any("Synced" in line for line in preview.machine_text(m)))

    def test_preview_of_a_rerun_names_kept_files(self):
        self.gen()
        readme = self.ws / "slotwise-api" / "README.md"
        readme.write_text(readme.read_text() + "\nEdited.\n")
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": [], "skipped": [], "manual": [], "failed": []}):
            _, out = self.run_preview()
        self.assertIn("kept, edited by a person", out)
        self.assertIn("README.md", out)
        api = out.split("  slotwise-web")[0]  # the slotwise-api block
        self.assertIn("unchanged:", api)
        self.assertNotIn("nothing would change", api)

    def test_a_rerun_with_no_change_says_so(self):
        self.gen()
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": [], "skipped": [], "manual": [], "failed": []}):
            _, out = self.run_preview()
        self.assertIn("nothing would change", out)
        self.assertNotIn("    changed:", out)

    def test_project_only_items_are_listed_per_planned_repo(self):
        """Before approval the repos do not exist, so the installer cannot show them; the preview does (ADR 0014)."""
        part = preview.project_part(self.profile)
        repos = part["repos"]
        self.assertTrue(any("pyright" in n for n in repos["slotwise-api"]), repos)
        self.assertFalse(any("pyright" in n or "flutter" in n.lower() for n in repos["slotwise-web"]), repos)
        self.assertTrue(any("flutter" in n.lower() for n in repos["slotwise-mobile"]), repos)
        self.assertEqual(repos["slotwise-infra"], [])
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": [], "skipped": [], "manual": [], "failed": []}):
            _, out = self.run_preview()
        self.assertIn("Into the repos, by the install step after generation", out)
        self.assertIn("slotwise-infra: nothing", out)

    def test_a_cloud_host_with_no_app_images_warns_before_approval(self):
        """#152 point 4: services-only Compose on a cloud host gets no deploy workflow; the preview says so."""
        self.make_real_draft()
        data = yaml.safe_load(self.profile.read_text())
        data["answers"]["F11"] = {"value": "docker-compose for services only (DB, cache), apps run natively", "source": "user"}
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": [], "skipped": [], "manual": [], "failed": []}):
            _, out = self.run_preview()
        self.assertIn("Before you approve:\n  No deploy workflow: F11", out)

    def test_install_failures_and_installed_items_are_shown(self):
        machine = {"would_install": [], "skipped": ["a@b", "c@d"], "manual": [], "failed": [{"item": "x@y", "error": "wrong marketplace"}]}
        with mock.patch.object(preview, "machine_part", lambda _p: machine):
            _, out = self.run_preview()
        self.assertIn("Cannot install x@y: wrong marketplace", out)
        self.assertIn("Already there, checked for updates on a real run: 2", out)

    def test_only_offerable_generators_are_listed_as_offered(self):
        entries = [
            {"name": "a", "prefix": "", "pack": "p", "status": "ready", "commands": ["gen a"]},
            {"name": "b", "prefix": "apps/web/", "pack": "p", "status": "ready", "commands": ["gen b"]},
            {
                "name": "b",
                "prefix": "apps/backend/",
                "pack": "q",
                "status": "toolchain-missing",
                "missing": ["install uv"],
                "commands": ["gen q"],
            },
            {"name": "c", "prefix": "", "pack": "p", "status": "done", "commands": ["gen c"]},
        ]
        with (
            mock.patch.object(preview, "load_packs_for_plan", lambda *a, **k: ({}, {})),
            mock.patch.object(preview, "stack_plan", lambda *a: entries),
        ):
            c = preview.commands_part(self.profile, ROOT, self.ws)
        # #98: as `stackpack.py run` does, a part whose toolchain is missing is skipped, not a reason to hold b/apps/web
        self.assertEqual([e["name"] for e in c["offered"]], ["a", "b"])
        text = "\n".join(preview.commands_text(c))
        self.assertIn("Not offered: b/apps/backend (q, toolchain-missing): install uv", text)
        self.assertIn("Not offered: c (p, done)", text)
        self.assertIn("b/apps/web (p): gen b", text)
        self.assertNotIn("waits for", text)

    def test_an_install_preview_that_cannot_run_hides_nothing_else(self):
        with mock.patch.object(preview, "INSTALL", self.ws / "missing-install.py"):
            code, out = self.run_preview()
        self.assertEqual(code, 0, out)
        self.assertIn("On this machine\n  Could not preview it:", out)
        self.assertIn("slotwise-api", out)

    def test_a_profile_that_is_not_ready_says_why(self):
        data = yaml.safe_load(self.profile.read_text())
        data["answers"]["A3"]["confirmed"] = False
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        with mock.patch.object(preview, "machine_part", lambda _p: {"would_install": [], "skipped": [], "manual": [], "failed": []}):
            code, out = self.run_preview()
        self.assertEqual(code, 1)
        self.assertIn("Could not preview the files", out)
        self.assertIn("A3", out)


if __name__ == "__main__":
    unittest.main()
