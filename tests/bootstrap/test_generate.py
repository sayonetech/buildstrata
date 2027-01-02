"""Tests for generate.py: repos, manifest, re-runs and prose slots."""

import fnmatch
import hashlib
import itertools
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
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
sys.path.insert(0, str(ROOT / "scripts"))

import conditions  # noqa: E402
import generate  # noqa: E402
import packs  # noqa: E402
from questionnaire import load_questions  # noqa: E402
from render import RenderError  # noqa: E402
from stacks import fit_backend  # noqa: E402

HAVE_GIT = shutil.which("git") is not None
HEADER = "# Generated from the workspace copy. Change that one and re-run bootstrap.\n"
MINI = FIXTURES / "templates-mini"
SLOT_OPEN = "<!-- buildstrata:prose about: One paragraph on what the product is and who it is for. -->"
SLOT_CLOSE = "<!-- /buildstrata:prose -->"


def tree(base: Path) -> dict:
    return {
        p.relative_to(base).as_posix(): p.read_bytes()
        for p in sorted(base.rglob("*"))
        if p.is_file() and ".git" not in p.relative_to(base).parts
    }


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class GenerateTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name) / "ws"
        (self.ws / "docs" / "requirements" / "source").mkdir(parents=True)
        shutil.copy(FIXTURES / "clinic-prd.md", self.ws / "docs" / "requirements" / "source" / "clinic-prd.md")
        self.profile = self.ws / "project-profile.yaml"
        shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)

    # helpers
    def edit(self, fn):
        data = yaml.safe_load(self.profile.read_text())
        fn(data)
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))

    def run_gen(self, **kw):
        return generate.generate(self.profile, kw.pop("out", self.ws), ROOT, kw.pop("templates", MINI))

    def repo(self, name="slotwise-api"):
        return self.ws / name

    def readme(self, name="slotwise-api"):
        return self.repo(name) / "README.md"

    # refusals
    def test_git_ignored_pack_files_are_not_copied(self):
        """A build cache a tool left in a pack's files (a .gradle folder) is ignored by git; it is not copied into
        the generated repo, while the pack's real files are."""
        with tempfile.TemporaryDirectory() as d:
            files = Path(d) / "files"
            (files / "android" / ".gradle").mkdir(parents=True)
            subprocess.run(["git", "init", "-q", d], check=True)
            (files / ".gitignore").write_text(".gradle/\n")
            (files / "android" / ".gradle" / "cache.lock").write_bytes(b"\x00\xdf")
            (files / "android" / "build.gradle.kts.tmpl").write_text("plugins {}\n")
            got = [rel for rel, _ in generate._tree(files, "")]
        self.assertEqual(got, [".gitignore", "android/build.gradle.kts"])

    def test_refuses_draft_profile(self):
        self.edit(lambda d: d.update(status="draft"))
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertIn("status", str(cm.exception))
        self.assertFalse(self.repo().exists())

    def test_refuses_profile_failing_ready_check(self):
        self.edit(lambda d: d["answers"]["A3"].update(confirmed=False))  # an unconfirmed PRD pre-fill
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertTrue(any("A3" in p for p in cm.exception.problems), cm.exception.problems)
        self.assertEqual([p.name for p in self.ws.iterdir() if p.is_dir()], ["docs"])

    def test_refuses_unsafe_project_slug(self):
        for bad in ("Bad Slug", "a--b", "-a", "a-", "a/b", "a;b", "A", "a\nb", "", "../x", "$(x)"):
            with self.subTest(slug=bad):
                self.edit(lambda d, bad=bad: d["project"].update(slug=bad))
                with self.assertRaises(generate.GenerateError) as cm:
                    self.run_gen()
                self.assertTrue(any("slug" in p for p in cm.exception.problems), cm.exception.problems)
                self.assertEqual([p.name for p in self.ws.iterdir() if p.is_dir()], ["docs"])

    def test_refuses_control_characters_in_project_name(self):
        for bad in ("Slot\nWise", "Slot\x1b[31mWise", "Slot\rWise", "Slot\x00Wise", "Slot\x7fWise"):
            with self.subTest(name=bad):
                self.edit(lambda d, bad=bad: d["project"].update(name=bad))
                with self.assertRaises(generate.GenerateError) as cm:
                    self.run_gen()
                self.assertTrue(any("project.name" in p for p in cm.exception.problems), cm.exception.problems)
                self.assertEqual([p.name for p in self.ws.iterdir() if p.is_dir()], ["docs"])

    def test_refuses_a_github_actions_expression_in_profile_text(self):
        # `${{` passes through the renderer untouched (workflows need it), so profile text must not carry one into a workflow
        cases = {
            "answers.C2": lambda d: d["answers"]["C2"].update(value="Next ${{ secrets.TOKEN }}"),
            "answers.I3 other": lambda d: d["answers"]["I3"].update(other="ruff ${{github.token}}"),
            "answers.J4": lambda d: d["answers"]["J4"].update(value=["GitHub", "a ${{ x }}"]),
            "project.name": lambda d: d["project"].update(name="Slot ${{ env.X }} Wise"),
            "repos[0].stack": lambda d: d["repos"][0].update(stack="FastAPI ${{ x }}"),
        }
        for where, change in cases.items():
            with self.subTest(where):
                self.edit(change)
                with self.assertRaises(generate.GenerateError) as cm:
                    self.run_gen()
                self.assertTrue(
                    any("${{" in p and where.split()[0].split("[")[0] in p for p in cm.exception.problems), cm.exception.problems
                )
                self.assertEqual([p.name for p in self.ws.iterdir() if p.is_dir()], ["docs"])
                shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)

    def test_accepts_a_plain_slug_and_a_name_with_punctuation(self):
        self.edit(lambda d: d["project"].update(name='Café & Co\'s "Orders" 2', slug="cafe-orders-2"))
        self.run_gen()
        self.assertTrue(self.repo().is_dir())

    def test_refuses_repo_path_outside_out(self):
        for bad in ("../x", "/abs/x", ".git", "a/.git/b", "a/../../x", ".GIT", "a/.Git/b", ".git.", ".git ", "git~1", "a/GIT~1"):
            with self.subTest(path=bad):
                self.edit(lambda d, bad=bad: d["repos"][0].update(path=bad))
                with self.assertRaises(generate.GenerateError) as cm:
                    self.run_gen()
                self.assertTrue(any("outside" in p for p in cm.exception.problems), cm.exception.problems)
                self.assertFalse((self.ws / "x").exists())
                shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)

    def test_refuses_a_repo_path_that_git_would_read_as_an_option(self):
        root = Path(self._tmp.name)
        for bad in ("--template=x", "--separate-git-dir=../x", "-c", "apps/-x", " -x", "\t--template=x"):
            with self.subTest(path=bad):
                self.edit(lambda d, bad=bad: d["repos"][0].update(path=bad))
                with self.assertRaises(generate.GenerateError) as cm:
                    self.run_gen()
                self.assertTrue(any("starts with `-`" in p for p in cm.exception.problems), cm.exception.problems)
                self.assertFalse((self.ws / ".git").exists(), "git init must not run in the workspace")
                self.assertFalse((root / "x").exists())
                self.assertFalse(self.repo("slotwise-web").exists(), "nothing is written")
                shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)

    def test_git_init_ends_its_options_and_passes_the_resolved_path(self):
        from unittest import mock

        with mock.patch.object(generate.subprocess, "run") as run:
            generate.git_init(Path("-odd"))
        path = str(Path("-odd").resolve())
        self.assertEqual(run.call_args_list[0].args[0], ["git", "init", "-q", "--", path])
        self.assertEqual(run.call_args_list[1].args[0], ["git", "-C", path, "symbolic-ref", "HEAD", "refs/heads/main"])

    def test_git_init_starts_on_main_whatever_the_persons_git_says(self):
        """#92: the workflows' push triggers name main; a git set to start repos on master must not win."""
        from unittest import mock

        repo = Path(self.ws) / "branchy"
        other = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "init.defaultBranch", "GIT_CONFIG_VALUE_0": "master"}
        with mock.patch.dict(os.environ, other):
            generate.git_init(repo)
        head = subprocess.run(["git", "-C", str(repo), "symbolic-ref", "HEAD"], capture_output=True, text=True, check=True)
        self.assertEqual(head.stdout.strip(), "refs/heads/main")

    def test_a_folder_where_a_file_goes_fails_before_any_write(self):
        (self.repo("slotwise-web") / "README.md").mkdir(parents=True)
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertTrue(any("is a folder where a file is needed" in p for p in cm.exception.problems), cm.exception.problems)
        self.assertFalse(self.repo().exists(), "the repos before it are not written")
        self.assertFalse((self.ws / ".gitignore").exists())

    def test_generated_modes_are_fixed_not_copied_from_the_templates(self):
        tpl = Path(self._tmp.name) / "tpl"
        (tpl / "common").mkdir(parents=True)
        (tpl / "common" / "loose.md").write_text("group and world writable\n")
        (tpl / "common" / "tight.sh").write_text("#!/bin/sh\necho hi\n")
        (tpl / "common" / "loose.md").chmod(0o777)
        (tpl / "common" / "tight.sh").chmod(0o600)
        self.run_gen(templates=tpl)
        self.assertEqual((self.repo() / "loose.md").stat().st_mode & 0o7777, 0o644)
        self.assertEqual((self.repo() / "tight.sh").stat().st_mode & 0o7777, 0o755)

    def test_refuses_overlapping_and_unknown_repos(self):
        self.edit(lambda d: d["repos"][1].update(path="slotwise-api/web"))
        with self.assertRaises(generate.GenerateError):
            self.run_gen()
        shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)
        self.edit(lambda d: d["repos"][0].update(kind="desktop"))
        with self.assertRaises(generate.GenerateError):
            self.run_gen()

    def test_render_error_stops_before_any_repo_is_written(self):
        bad = Path(self._tmp.name) / "bad-templates"
        (bad / "common").mkdir(parents=True)
        (bad / "common" / "x.md.tmpl").write_text("{{ZZ99}}")
        with self.assertRaises(RenderError):
            self.run_gen(templates=bad)
        self.assertFalse(self.repo().exists())

    # first run
    def test_creates_each_repo_with_git_init(self):
        report = self.run_gen()
        self.assertEqual([r["name"] for r in report["repos"]], ["slotwise-api", "slotwise-web", "slotwise-mobile", "slotwise-infra"])
        for r in report["repos"]:
            self.assertTrue((self.ws / r["path"] / ".git").is_dir(), r["path"])
            self.assertFalse(r["existed"])
            self.assertEqual((r["kept"], r["new"]), ([], []))
        self.assertFalse((self.ws / ".git").exists(), "the workspace itself is not a repo")
        self.assertEqual(self.readme().read_text().splitlines()[0], "# SlotWise")
        self.assertIn("backend: FastAPI", (self.repo() / "Makefile").read_text())
        self.assertFalse((self.repo() / "package.json").exists())  # kind templates go to their own kind
        self.assertTrue((self.repo("slotwise-web") / "package.json").is_file())
        self.assertTrue((self.repo("slotwise-infra") / "main.tf").is_file())

    def test_kind_templates_only_for_their_kind_and_modes_kept(self):
        self.run_gen()
        self.assertTrue((self.repo("slotwise-mobile") / "pubspec.yaml").is_file())
        self.assertFalse((self.repo("slotwise-mobile") / "Makefile").exists())
        self.assertTrue((self.repo() / "run.sh").stat().st_mode & 0o100, "exec bit kept")

    def test_empty_render_is_skipped_and_reported(self):
        report = self.run_gen()
        self.assertFalse((self.repo() / "web-note.md").exists())
        self.assertEqual(report["repos"][0]["skipped"], ["web-note.md"])

    def test_copies_profile_with_header_and_requirements(self):
        self.run_gen()
        for name in ("slotwise-api", "slotwise-infra"):
            copy = (self.repo(name) / "project-profile.yaml").read_text()
            self.assertTrue(copy.startswith(HEADER))
            self.assertEqual(copy[len(HEADER) :], self.profile.read_text())
            self.assertEqual(
                (self.repo(name) / "docs/requirements/source/clinic-prd.md").read_bytes(),
                (self.ws / "docs/requirements/source/clinic-prd.md").read_bytes(),
            )

    def test_copies_the_estimate_but_not_the_workspace_actuals(self):
        est = self.ws / "docs/estimation"
        (est / "actuals").mkdir(parents=True)
        (est / "sheet.md").write_text("Phase 1: 160 h\n")
        (est / "estimate.yaml").write_text("version: 1\n")
        (est / "actuals/2026-02-01-x.yaml").write_text("hours: 3\n")
        self.run_gen()
        for name in ("slotwise-api", "slotwise-infra"):
            copy = self.repo(name) / "docs/estimation"
            self.assertEqual((copy / "sheet.md").read_text(), "Phase 1: 160 h\n")
            self.assertEqual((copy / "estimate.yaml").read_text(), "version: 1\n")
            self.assertFalse((copy / "actuals").exists(), "each repo logs its own hours")

    def test_apps_repo_renders_kind_templates_under_apps(self):
        self.edit(
            lambda d: d.update(
                repos=[{"name": "slotwise", "kind": "apps", "stack": "FastAPI + Next.js (React) + Flutter", "path": "slotwise"}]
            )
        )
        report = self.run_gen()
        base = self.ws / "slotwise"
        self.assertEqual(len(report["repos"]), 1)
        self.assertIn("README.md", tree(base))  # common stays at the root
        self.assertTrue((base / "apps/backend/Makefile").is_file())
        self.assertTrue((base / "apps/web/package.json").is_file())
        self.assertTrue((base / "apps/mobile/pubspec.yaml").is_file())
        self.assertFalse((base / "Makefile").exists())
        self.assertFalse((base / "apps/infra").exists())

    def test_apps_repo_leaves_out_parts_the_gates_close(self):
        self.edit(lambda d: d.update(repos=[{"name": "slotwise", "kind": "apps", "stack": "FastAPI", "path": "slotwise"}]))
        self.edit(lambda d: d["answers"]["E1"].update(value="No"))
        self.edit(lambda d: d["answers"].pop("E2", None))
        self.run_gen()
        self.assertFalse((self.ws / "slotwise/apps/mobile").exists())
        self.assertTrue((self.ws / "slotwise/apps/web").is_dir())

    def test_manifest_lists_every_written_file_with_sha256(self):
        report = self.run_gen()
        for r in report["repos"]:
            repo = self.ws / r["path"]
            manifest = json.loads((repo / ".buildstrata/manifest.json").read_text())["files"]
            generated = [f for f in r["written"] if not f.startswith("docs/requirements/")]
            self.assertEqual(sorted(manifest), sorted(generated))
            for rel, sha in manifest.items():
                self.assertEqual(sha, hashlib.sha256((repo / rel).read_bytes()).hexdigest(), rel)
        self.assertNotIn("web-note.md", manifest)

    def test_report_lists_empty_prose_slots(self):
        report = self.run_gen()
        slots = [p for p in report["prose"] if p["repo"] == "slotwise-api"]
        self.assertEqual(
            slots,
            [
                {
                    "repo": "slotwise-api",
                    "file": "README.md",
                    "slot": "about",
                    "brief": "One paragraph on what the product is and who it is for.",
                }
            ],
        )
        self.assertEqual(len(report["prose"]), 4)  # one per repo
        self.assertIn(SLOT_OPEN + "\n" + SLOT_CLOSE, self.readme().read_text())  # body written empty

    def test_normalize_empties_every_prose_body(self):
        text = f"a\n{SLOT_OPEN}\nfilled\n{SLOT_CLOSE}\nb\n<!-- buildstrata:prose two: x -->y<!-- /buildstrata:prose -->\n"
        self.assertEqual(
            generate.normalize(text),
            f"a\n{SLOT_OPEN}\n{SLOT_CLOSE}\nb\n<!-- buildstrata:prose two: x -->\n<!-- /buildstrata:prose -->\n",
        )
        self.assertEqual(generate.digest(text), generate.digest(generate.normalize(text)))

    # re-runs
    def test_rerun_is_byte_identical(self):
        self.run_gen()
        first = tree(self.ws)
        report = self.run_gen()
        self.assertEqual(tree(self.ws), first)
        self.assertTrue(all(r["existed"] and r["kept"] == [] and r["new"] == [] for r in report["repos"]))

    def test_rerun_keeps_filled_prose(self):
        self.run_gen()
        filled = SLOT_OPEN + "\nSlotWise books clinic visits.\n" + SLOT_CLOSE
        text = self.readme().read_text().replace(SLOT_OPEN + "\n" + SLOT_CLOSE, filled)
        self.readme().write_text(text)
        report = self.run_gen()
        self.assertEqual(self.readme().read_text(), text)
        self.assertFalse(self.readme().with_name("README.md.buildstrata-new").exists())
        self.assertEqual(report["repos"][0]["kept"], [])
        self.assertNotIn("slotwise-api", [p["repo"] for p in report["prose"] if p["file"] == "README.md"])

    def test_rerun_rerenders_unchanged_file_from_a_changed_profile(self):
        self.run_gen()
        self.edit(lambda d: d["project"].update(name="SlotWise Two"))
        self.run_gen()
        self.assertTrue(self.readme().read_text().startswith("# SlotWise Two"))

    def test_rerun_human_edit_writes_buildstrata_new(self):
        self.run_gen()
        mine = self.readme().read_text() + "\nMy own section.\n"
        self.readme().write_text(mine)
        self.edit(lambda d: d["project"].update(name="SlotWise Two"))
        report = self.run_gen()
        self.assertEqual(self.readme().read_text(), mine)
        new = self.readme().with_name("README.md.buildstrata-new")
        self.assertTrue(new.read_text().startswith("# SlotWise Two"))
        r = report["repos"][0]
        self.assertEqual((r["kept"], r["new"]), (["README.md"], ["README.md.buildstrata-new"]))
        self.assertNotIn("README.md", r["written"])
        again = self.run_gen()  # still a human file: still left alone
        self.assertEqual(self.readme().read_text(), mine)
        self.assertEqual(again["repos"][0]["kept"], ["README.md"])

    def test_a_repo_with_nothing_in_docker_gets_no_compose_file(self):
        """#145: the web repo got `services:` with nothing under it, which Docker refuses."""
        services_only = "docker-compose for services only (DB, cache), apps run natively"
        self.edit(lambda d: d["answers"]["F11"].update(value=services_only))
        self.run_gen(templates=ROOT / "templates")
        web, api = self.repo("slotwise-web"), self.repo("slotwise-api")
        self.assertFalse((web / "docker-compose.yml").exists())
        self.assertFalse((web / "docs" / "docker.md").exists())
        self.assertNotIn("docker compose", (web / "Makefile").read_text())
        self.assertTrue((api / "docker-compose.yml").is_file())
        self.assertIn("HOST_DB_PORT", (api / "docs" / "docker.md").read_text())  # #147

    def test_no_buildstrata_new_beside_a_file_that_is_the_same(self):
        """#165: a file we did not write (a generator's), with the bytes we would write, got a copy of itself."""
        self.run_gen()
        readme, new = self.readme(), self.readme().with_name("README.md.buildstrata-new")
        manifest = self.repo() / ".buildstrata" / "manifest.json"
        data = json.loads(manifest.read_text())
        del data["files"]["README.md"]  # as if the generator had written it
        manifest.write_text(json.dumps(data))
        new.write_text(readme.read_text())  # and an earlier run had left a copy, made the same by a formatter
        report = self.run_gen()["repos"][0]
        self.assertFalse(new.exists())
        self.assertNotIn("README.md.buildstrata-new", report["new"])
        self.assertNotIn("README.md", report["kept"])

    def test_a_file_that_is_the_same_gets_a_current_digest(self):
        """Review of #170: with an old or missing digest, a later template change would look like a person's edit."""
        for case in ("missing", "old"):
            with self.subTest(case=case):
                self.run_gen()
                manifest = self.repo() / ".buildstrata" / "manifest.json"
                data = json.loads(manifest.read_text())
                if case == "missing":
                    del data["files"]["README.md"]
                else:
                    data["files"]["README.md"] = "0" * 64
                manifest.write_text(json.dumps(data))
                self.run_gen()
                recorded = json.loads(manifest.read_text())["files"].get("README.md")
                self.assertEqual(recorded, generate.digest(self.readme().read_text()))

    def test_a_copy_made_the_same_later_is_removed(self):
        """#165: `check` formats the app after generate.py wrote the copy; the first commit must not get it."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "src").mkdir()
            (root / "src" / "a.css").write_text("x\n")
            (root / "src" / "a.css.buildstrata-new").write_text("x\n")
            (root / "b.kt").write_text("mine\n")
            (root / "b.kt.buildstrata-new").write_text("ours\n")
            (root / "gone.buildstrata-new").write_text("x\n")
            self.assertEqual(generate.drop_same_copies(root), ["src/a.css.buildstrata-new"])
            self.assertEqual(sorted(p.name for p in root.rglob("*.buildstrata-new")), ["b.kt.buildstrata-new", "gone.buildstrata-new"])

    def test_stale_buildstrata_new_is_removed_once_file_is_unchanged(self):
        self.run_gen()
        orig = self.readme().read_text()
        self.readme().write_text(orig + "x")
        self.run_gen()
        self.readme().write_text(orig)  # the person reverted
        self.run_gen()
        self.assertFalse(self.readme().with_name("README.md.buildstrata-new").exists())

    def test_rerun_missing_file_is_rendered_again(self):
        self.run_gen()
        (self.repo() / "Makefile").unlink()
        report = self.run_gen()
        self.assertIn("backend: FastAPI", (self.repo() / "Makefile").read_text())
        self.assertIn("Makefile", report["repos"][0]["written"])

    def test_rerun_does_not_bring_back_moved_requirements(self):
        self.run_gen()
        (self.repo() / "docs/requirements/source/clinic-prd.md").unlink()
        self.run_gen()
        self.assertFalse((self.repo() / "docs/requirements/source/clinic-prd.md").exists())

    def test_existing_repo_not_reinitialised(self):
        self.repo().mkdir()
        subprocess.run(["git", "init", "-q", str(self.repo())], check=True)
        (self.repo() / "wip.txt").write_text("uncommitted")
        (self.repo() / ".git" / "sentinel").write_text("keep")
        report = self.run_gen()
        self.assertTrue(report["repos"][0]["existed"])
        self.assertFalse(report["repos"][1]["existed"])
        status = subprocess.run(["git", "-C", str(self.repo()), "status", "--porcelain"], capture_output=True, text=True).stdout
        self.assertIn("wip.txt", status)
        self.assertEqual((self.repo() / "wip.txt").read_text(), "uncommitted")
        self.assertEqual((self.repo() / ".git" / "sentinel").read_text(), "keep")  # git init did not run again

    def test_rerun_touches_only_the_edited_file(self):
        self.run_gen()
        text = self.readme().read_text().replace(SLOT_OPEN + "\n" + SLOT_CLOSE, SLOT_OPEN + "\nFilled.\n" + SLOT_CLOSE)
        self.readme().write_text(text)
        (self.repo() / "Makefile").write_text("mine\n")
        before = tree(self.ws)
        self.run_gen()
        after = tree(self.ws)
        self.assertEqual(after.pop("slotwise-api/Makefile.buildstrata-new").decode(), "backend: FastAPI\n")
        self.assertEqual(after, before)

    def test_refuses_symlinked_destination(self):
        outside = Path(self._tmp.name) / "outside.txt"
        outside.write_text("secret")
        self.repo().mkdir()
        (self.repo() / "README.md").symlink_to(outside)
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertIn("symlink", str(cm.exception))
        self.assertEqual(outside.read_text(), "secret")
        self.assertFalse((self.repo() / "Makefile").exists())  # nothing written anywhere
        self.assertFalse((self.ws / "slotwise-web").exists())

    def test_refuses_symlinked_repo_folder(self):
        elsewhere = Path(self._tmp.name) / "elsewhere"
        elsewhere.mkdir()
        (self.ws / "slotwise-api").symlink_to(elsewhere)
        with self.assertRaises(generate.GenerateError):
            self.run_gen()
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_refuses_symlinked_subfolder(self):
        elsewhere = Path(self._tmp.name) / "elsewhere"
        elsewhere.mkdir()
        self.repo().mkdir()
        (self.repo() / ".buildstrata").symlink_to(elsewhere)
        with self.assertRaises(generate.GenerateError):
            self.run_gen()
        self.assertEqual(list(elsewhere.iterdir()), [])

    def test_requirements_symlinks_are_skipped_and_reported(self):
        secret = Path(self._tmp.name) / "secret.txt"
        secret.write_text("secret")
        (self.ws / "docs/requirements/source/link.txt").symlink_to(secret)
        report = self.run_gen()
        self.assertFalse((self.repo() / "docs/requirements/source/link.txt").exists())
        self.assertIn("docs/requirements/source/link.txt", report["repos"][0]["skipped"])
        self.assertTrue((self.repo() / "docs/requirements/source/clinic-prd.md").is_file())

    def test_bad_manifest_and_non_utf8_file_are_problems_before_writing(self):
        self.run_gen()
        (self.repo() / ".buildstrata/manifest.json").write_text("{nope")
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertIn("manifest.json", str(cm.exception))
        (self.repo() / ".buildstrata/manifest.json").write_text('{"files": {}}')
        (self.repo() / "Makefile").write_bytes(b"\xff\xfe")
        before = tree(self.ws)
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertIn("Makefile", str(cm.exception))
        self.assertEqual(tree(self.ws), before)

    def test_slot_without_closer_is_an_error_naming_file_and_slot(self):
        bad = Path(self._tmp.name) / "bad-templates"
        (bad / "common").mkdir(parents=True)
        (bad / "common" / "x.md").write_text(
            "<!-- buildstrata:prose one: a -->\ntext\n<!-- buildstrata:prose two: b -->\n<!-- /buildstrata:prose -->\n"
        )
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen(templates=bad)
        self.assertIn("x.md", str(cm.exception))
        self.assertIn("'one'", str(cm.exception))
        self.assertFalse(self.repo().exists())

    def test_planted_symlink_at_old_temp_name_is_not_written_through(self):
        outside = Path(self._tmp.name) / "outside.txt"
        outside.write_text("secret")
        self.repo().mkdir()
        (self.repo() / "README.md.buildstrata-tmp").symlink_to(outside)
        (self.ws / ".gitignore.buildstrata-tmp").symlink_to(outside)
        self.run_gen()
        self.assertEqual(outside.read_text(), "secret")
        self.assertTrue(self.readme().read_text().startswith("# SlotWise"))
        self.assertIn("/slotwise-api/", (self.ws / ".gitignore").read_text())

    def test_refuses_symlinked_docs_or_requirements_folder(self):
        elsewhere = Path(self._tmp.name) / "elsewhere"
        (elsewhere / "requirements").mkdir(parents=True)
        (elsewhere / "requirements" / "leak.md").write_text("leak")
        shutil.rmtree(self.ws / "docs")
        (self.ws / "docs").symlink_to(elsewhere)
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertIn("symlink", str(cm.exception))
        self.assertFalse(self.repo().exists())
        (self.ws / "docs").unlink()
        (self.ws / "docs").mkdir()
        (self.ws / "docs" / "requirements").symlink_to(elsewhere / "requirements")
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertIn("symlink", str(cm.exception))
        self.assertFalse(self.repo().exists())

    def test_workspace_gitignore_lists_repo_paths(self):
        self.run_gen()
        gi = self.ws / ".gitignore"
        self.assertEqual(gi.read_text().splitlines(), ["/slotwise-api/", "/slotwise-web/", "/slotwise-mobile/", "/slotwise-infra/"])
        gi.write_text("# mine\n/slotwise-web/\nnode_modules/")  # no trailing newline
        self.run_gen()
        self.assertEqual(
            gi.read_text().splitlines(),
            ["# mine", "/slotwise-web/", "node_modules/", "/slotwise-api/", "/slotwise-mobile/", "/slotwise-infra/"],
        )
        before = gi.read_bytes()
        self.run_gen()
        self.assertEqual(gi.read_bytes(), before)

    def test_out_can_differ_from_workspace(self):
        out = Path(self._tmp.name) / "elsewhere"
        self.run_gen(out=out)
        self.assertTrue((out / "slotwise-api" / ".git").is_dir())
        self.assertTrue((out / "slotwise-api/docs/requirements/source/clinic-prd.md").is_file())
        self.assertTrue((out / ".gitignore").is_file())


GOLDEN = Path(__file__).resolve().parent / "golden" / "clinic"
NO_PACK_GOLDEN = Path(__file__).resolve().parent / "golden" / "no-pack"
REPOS = ["slotwise-api", "slotwise-web", "slotwise-mobile", "slotwise-infra"]
ADR_SKELETONS = [
    "docs/adr/0001-architecture-style.md",
    "docs/adr/0002-stack.md",
    "docs/adr/0003-database.md",
    "docs/adr/0004-authentication.md",
    "docs/adr/0005-hosting.md",
    "docs/adr/0006-ci-cd.md",
]


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class RealTemplatesTest(unittest.TestCase):
    """The shipped templates/ rendered for the clinic fixture profile."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name) / "ws"
        (self.ws / "docs" / "requirements" / "source").mkdir(parents=True)
        shutil.copy(FIXTURES / "clinic-prd.md", self.ws / "docs" / "requirements" / "source" / "clinic-prd.md")
        self.profile = self.ws / "project-profile.yaml"
        shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)

    def run_gen(self):
        return generate.generate(self.profile, self.ws, ROOT)

    def edit(self, fn):
        data = yaml.safe_load(self.profile.read_text())
        fn(data)
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))

    def test_paths_in_generated_markdown_exist(self):
        """#144, #166: a path written as code in a generated Markdown file names a file of that repo. Allowed: files a
        later step writes, and the app repos' own files that the infrastructure repo points to."""
        later = {"docs/estimation/changes.md", "docs/adr/README.md"}  # the estimate change log; an optional ADR index
        other_repos = {("slotwise-infra", "docs/deploy.md")}
        ref = re.compile(r"`((?:docs|\.github|\.claude)/[A-Za-z0-9_./-]+\.(?:md|ya?ml))`")
        self.run_gen()
        for repo in REPOS:
            base = self.ws / repo
            for md in base.rglob("*.md"):
                for path in ref.findall(md.read_text()):
                    if path in later or (repo, path) in other_repos:
                        continue
                    with self.subTest(file=f"{repo}/{md.relative_to(base)}", path=path):
                        self.assertTrue((base / path).exists())

    def test_clients_are_told_where_the_contract_is_and_how_it_changes(self):
        """#166: web and mobile name the contract's repo, path and version; D15's rule is in CLAUDE.md and build-feature."""
        self.run_gen()
        for repo in ("slotwise-web", "slotwise-mobile"):
            with self.subTest(repo=repo):
                claude = (self.ws / repo / "CLAUDE.md").read_text()
                self.assertIn("`openapi.json` in the `slotwise-api` repo", claude)
                self.assertIn("version 1 (`/api/v1`)", claude)
                ref = (self.ws / repo / "docs" / "api-reference.md").read_text()
                self.assertIn("`openapi.json` in the `slotwise-api` repo", ref)
        api = (self.ws / "slotwise-api" / "CLAUDE.md").read_text()
        self.assertIn("`openapi.json` is the API contract", api)
        for repo in REPOS:
            with self.subTest(repo=repo):
                claude = (self.ws / repo / "CLAUDE.md").read_text()
                self.assertIn("- Versioning (D15): Version in the URL (/v1) + 6-month deprecation notice before breaking changes.", claude)
                self.assertIn("six months", claude)
                skill = (self.ws / repo / ".claude" / "skills" / "build-feature" / "SKILL.md").read_text()
                self.assertNotIn("workflow step 2c", skill)
                self.assertIn('`CLAUDE.md`, "API contract"', skill)

        def no_versioning(d):
            d["answers"]["D15"] = {"value": "No versioning", "source": "user"}

        self.edit(no_versioning)
        self.run_gen()
        claude = (self.ws / "slotwise-web" / "CLAUDE.md").read_text()
        self.assertIn("- Versioning (D15): No versioning.", claude)
        self.assertNotIn("six months", claude)

    def test_generated_files_name_only_skills_buildstrata_has(self):
        """#166: the README sent people to buildstrata:api-contract and other skills not released yet."""
        have = {d.name for d in (ROOT / "skills").iterdir() if (d / "SKILL.md").is_file()}
        self.run_gen()
        for repo in REPOS:
            base = self.ws / repo
            for f in base.rglob("*"):
                if f.is_file() and f.suffix in (".md", ".yml", ".yaml", ".json") and f.name != "project-profile.yaml":
                    for name in set(re.findall(r"buildstrata:([a-z][a-z-]*)", f.read_text())) - {"prose"}:
                        with self.subTest(file=f"{repo}/{f.relative_to(base)}", skill=name):
                            self.assertIn(name, have)

    def test_state_lists_the_open_questions(self):
        """#144: STATE.md gave docs/architecture.md, which no repo has, as the place of the open questions."""
        out = self.run_gen()
        text = (self.ws / "slotwise-api" / "STATE.md").read_text()
        self.assertNotIn("architecture.md", text)
        self.assertIn("`open_questions` in `project-profile.yaml`", text)
        self.assertIn(("STATE.md", "open-questions"), {(p["file"], p["slot"]) for p in out["prose"] if p["repo"] == "slotwise-api"})

    def test_accepted_adrs_hold_no_instruction_to_the_writer(self):
        """#143: the rule, the options weighed and the consequences are prose slots the skill fills (TODO: where the
        sources say nothing), never "Add ..." lines left in an Accepted ADR."""
        out = self.run_gen()
        for repo in REPOS:
            for adr in sorted((self.ws / repo / "docs" / "adr").glob("0*.md")):
                text = adr.read_text()
                with self.subTest(adr=f"{repo}/{adr.name}"):
                    self.assertIn("- Status: Accepted", text)
                    body = generate.PROSE.sub("", text)  # the slots' briefs are instructions to the skill, not text
                    self.assertNotRegex(body, r"(?m)^\s*- (Rule: |Reversibility: )?Add ")
                    for slot in ("rule", "options", "consequences"):
                        self.assertIn(f"<!-- buildstrata:prose {slot}: ", text)
        reported = {(p["file"], p["slot"]) for p in out["prose"] if p["repo"] == "slotwise-api"}
        self.assertIn(("docs/adr/0003-database.md", "rule"), reported)

    def test_compliance_answer_carries_the_starting_point_note(self):
        """#113: G1 set to a framework puts the answer and the not-legal-advice note in CLAUDE.md; None puts neither."""
        self.run_gen()
        text = (self.ws / "slotwise-api" / "CLAUDE.md").read_text()
        self.assertIn("- Compliance: DPDP Act (India).", text)
        # word for word the note the question screen shows: the yaml `note` and the template must not drift (PR review)
        note = next(q for q in load_questions(ROOT / "data" / "questionnaire.yaml") if q["id"] == "G1")["note"]
        self.assertIn(f"- Compliance: DPDP Act (India). {note}\n", text)

        def none(d):
            d["answers"]["G1"] = {"value": ["None"], "source": "user"}

        self.edit(none)
        self.run_gen()
        text = (self.ws / "slotwise-api" / "CLAUDE.md").read_text()
        self.assertNotIn("Compliance:", text)
        self.assertNotIn("not legal advice", text)

    def test_local_only_has_no_cloud_words(self):
        """ADR 0039: F2 = Not yet (local only) leaves no cloud wording, deploy workflows or infra repo."""
        skipped = ("F1", "F3", "F7", "F9", "F14", "F15", "L3", "N4", "N5", "N6", "N8", "K4")

        def local_only(d):
            d["answers"]["F2"] = {"value": "Not yet (local only)", "source": "user"}
            d["answers"]["F4"] = {"value": "dev only", "source": "user"}
            d["answers"]["D7"] = {"value": "The framework's own auth (sessions or JWT)", "source": "user"}
            for qid in skipped:
                d["answers"].pop(qid, None)
            d["repos"] = [r for r in d["repos"] if r["kind"] != "infra"]

        self.edit(local_only)
        self.run_gen()
        for name in ("slotwise-api", "slotwise-web"):
            repo = self.ws / name
            with self.subTest(repo=name):
                workflows = {p.name for p in (repo / ".github" / "workflows").glob("*.yml")}
                for gone in ("deploy.yml", "deploy-main.yml", "deploy-production.yml", "rollback.yml", "infra.yml"):
                    self.assertNotIn(gone, workflows)
                docs = {
                    rel: (repo / rel).read_text()
                    for rel in ("CLAUDE.md", "docs/deploy.md", "docs/adr/0005-hosting.md")
                    if (repo / rel).exists()
                }
                self.assertIn("CLAUDE.md", docs)
                for rel, text in docs.items():
                    with self.subTest(file=rel):
                        self.assertIn("Not hosted yet", text)
                        for word in ("AWS", "EC2", "CloudWatch", "Terraform"):
                            self.assertNotIn(word, text)
                # no runbook for a deploy that cannot run, and no generated doc names a missing workflow (review)
                self.assertFalse((repo / "docs/runbooks/deploy.md").exists())
                self.assertFalse((repo / "docs/runbooks/rollback.md").exists())
                self.assertFalse((repo / ".claude/agents/deployment-helper.md").exists())
                for path in [*repo.glob("docs/**/*.md"), *repo.glob(".claude/**/*.md"), repo / "CLAUDE.md"]:
                    text = path.read_text()
                    with self.subTest(file=str(path.relative_to(repo))):
                        for word in ("(local only) console", "rollback.yml", "deploy.yml"):
                            self.assertNotIn(word, text)

    def test_golden_tree_matches(self):
        self.run_gen()
        if os.environ.get("UPDATE_GOLDEN"):
            shutil.rmtree(GOLDEN, ignore_errors=True)
            for name in REPOS:
                for rel, data in tree(self.ws / name).items():
                    (GOLDEN / name / rel).parent.mkdir(parents=True, exist_ok=True)
                    (GOLDEN / name / rel).write_bytes(data)
                    (GOLDEN / name / rel).chmod((self.ws / name / rel).stat().st_mode & 0o755)
        self.assertEqual(sorted(p.name for p in GOLDEN.iterdir()), sorted(REPOS))
        for name in REPOS:
            got, want = tree(self.ws / name), tree(GOLDEN / name)
            self.assertEqual(sorted(got), sorted(want), name)
            for rel in want:
                with self.subTest(repo=name, file=rel):
                    self.assertEqual(got[rel].decode(), want[rel].decode())
                    self.assertEqual(os.access(self.ws / name / rel, os.X_OK), os.access(GOLDEN / name / rel, os.X_OK))
                    # nothing machine-specific may leak into a generated file
                    self.assertNotIn(self._tmp.name, got[rel].decode())

    def test_stack_without_pack_unchanged(self):
        server_rendered = "Server-rendered by the backend (templates + HTMX / Hotwire)"  # every backend option has a pack

        def no_pack(d):
            d["repos"][1]["stack"] = server_rendered
            d["answers"]["C2"]["value"] = server_rendered
            d["answers"]["C4"]["value"] = "Tailwind only"  # shadcn/ui fits React only (#45)

        self.edit(no_pack)
        self.run_gen()
        for rel in (".claude/hooks/commands.sh", ".github/workflows/ci.yml"):
            got = (self.ws / "slotwise-web" / rel).read_bytes()
            want = NO_PACK_GOLDEN / Path(rel).name
            if os.environ.get("UPDATE_GOLDEN"):
                want.parent.mkdir(parents=True, exist_ok=True)
                want.write_bytes(got)
            with self.subTest(file=rel):
                self.assertEqual(got.decode(), want.read_text())

    def test_adr_skeletons_rendered_when_workspace_has_none(self):
        self.run_gen()
        for name in REPOS:
            adrs = sorted(p.relative_to(self.ws / name).as_posix() for p in (self.ws / name / "docs/adr").glob("*.md"))
            self.assertEqual(adrs, ADR_SKELETONS, name)
        text = (self.ws / "slotwise-api" / ADR_SKELETONS[0]).read_text()
        self.assertIn("- Status: Accepted\n", text, "the skeletons record answers the tech lead already approved")
        self.assertIn("- Date: 2026-12-24\n", text, "the approval date (approved_at)")
        self.assertNotIn("Proposed", text)
        self.assertIn("<!-- buildstrata:prose context:", text)

    def test_set_aside_workspace_adrs_are_not_copied(self):
        aside = self.ws / "docs" / "adr" / "superseded"
        aside.mkdir(parents=True)
        (aside / "0001-use-a-message-queue.md").write_text("# 1. Use a message queue\n\n- Status: Proposed\n")
        (aside / "architecture.md").write_text("# Discarded proposal\n")
        report = self.run_gen()
        for name in REPOS:
            adrs = sorted(p.relative_to(self.ws / name).as_posix() for p in (self.ws / name / "docs/adr").rglob("*.md"))
            self.assertEqual(adrs, ADR_SKELETONS, f"{name}: set-aside ADRs are not live decisions; the skeletons stand in")
        self.assertFalse(any("superseded" in r for r in report["repos"][0]["written"]))

    def test_live_workspace_adrs_are_copied_and_set_aside_ones_are_not(self):
        adr = self.ws / "docs" / "adr"
        (adr / "superseded").mkdir(parents=True)
        (adr / "0001-use-modular-monolith.md").write_text("# 1. Use a modular monolith\n")
        (adr / "superseded" / "0002-use-a-message-queue.md").write_text("# 2. Use a message queue\n")
        self.run_gen()
        for name in REPOS:
            found = sorted(p.relative_to(self.ws / name / "docs/adr").as_posix() for p in (self.ws / name / "docs/adr").rglob("*.md"))
            self.assertEqual(found, ["0001-use-modular-monolith.md"], name)

    def test_workspace_adrs_copied_instead_of_skeletons(self):
        adr = self.ws / "docs" / "adr"
        adr.mkdir(parents=True)
        (adr / "0001-use-modular-monolith.md").write_text("# 1. Use a modular monolith\n")
        report = self.run_gen()
        for name in REPOS:
            found = sorted(p.name for p in (self.ws / name / "docs/adr").glob("*.md"))
            self.assertEqual(found, ["0001-use-modular-monolith.md"], name)
        self.assertEqual((self.ws / "slotwise-api/docs/adr/0001-use-modular-monolith.md").read_text(), "# 1. Use a modular monolith\n")
        self.assertIn("docs/adr/0001-use-modular-monolith.md", report["repos"][0]["written"])
        self.assertFalse(any("docs/adr/0002" in r for r in report["repos"][0]["written"]))

    def test_workspace_adr_symlink_is_refused(self):
        outside = Path(self._tmp.name) / "outside"
        outside.mkdir()
        (outside / "0001-x.md").write_text("secret\n")
        (self.ws / "docs" / "adr").symlink_to(outside, target_is_directory=True)
        with self.assertRaises(generate.GenerateError):
            self.run_gen()
        self.assertFalse((self.ws / "slotwise-api").exists())

    def test_workspace_adrs_are_not_overwritten_on_rerun(self):
        adr = self.ws / "docs" / "adr"
        adr.mkdir(parents=True)
        (adr / "0001-x.md").write_text("one\n")
        self.run_gen()
        (self.ws / "slotwise-api/docs/adr/0001-x.md").write_text("edited\n")
        self.run_gen()
        self.assertEqual((self.ws / "slotwise-api/docs/adr/0001-x.md").read_text(), "edited\n")

    def test_k1_documents_follow_the_k1_answer(self):
        self.run_gen()  # the fixture holds K1's house default
        api = self.ws / "slotwise-api"
        for rel in ("GLOSSARY.md", "CHANGELOG.md", "docs/release-notes.md", "docs/api-reference.md"):
            self.assertTrue((api / rel).is_file(), rel)
        self.assertFalse((api / "docs" / "user-manual.md").exists())
        shutil.rmtree(api)
        self.edit(lambda d: d["answers"]["K1"].update(value=["Glossary (GLOSSARY.md)"]))
        self.run_gen()
        self.assertTrue((api / "GLOSSARY.md").is_file())
        for rel in ("CHANGELOG.md", "docs/release-notes.md", "docs/api-reference.md"):
            self.assertFalse((api / rel).exists(), rel)

    def test_k1_unanswered_writes_no_stubs(self):
        self.edit(lambda d: d["answers"].pop("K1"))
        self.run_gen()
        self.assertFalse((self.ws / "slotwise-api" / "GLOSSARY.md").exists())

    def test_m6_rule_prints_the_answer_and_vanishes_without_it(self):
        m6 = yaml.safe_load((ROOT / "data" / "questionnaire.yaml").read_text())
        text = next(q for s in m6["sections"] for q in s["questions"] if q["id"] == "M6")["options"][0]
        self.run_gen()
        self.assertIn(text, (self.ws / "slotwise-api" / "CLAUDE.md").read_text())
        shutil.rmtree(self.ws / "slotwise-api")
        self.edit(lambda d: d["answers"].pop("M6"))
        self.run_gen()
        self.assertNotIn("revised estimate", (self.ws / "slotwise-api" / "CLAUDE.md").read_text())

    def test_makefile_holds_no_free_text_from_the_profile(self):
        self.edit(lambda d: d["project"].update(name="Bob's $(touch pwned) `whoami` clinic"))
        self.run_gen()
        make = (self.ws / "slotwise-api" / "Makefile").read_text()
        for bad in ("Bob", "pwned", "whoami"):
            self.assertNotIn(bad, make)
        self.assertIn("slotwise", make)  # the slug is allowed: it is validated to [a-z0-9-]

    def test_hook_wording_only_with_lefthook(self):
        self.run_gen()
        for f in ("CLAUDE.md", "CONTRIBUTING.md"):
            self.assertIn("git hooks", (self.ws / "slotwise-api" / f).read_text(), f)
        shutil.rmtree(self.ws / "slotwise-api")
        self.edit(lambda d: d["answers"]["I9"].update(value="None"))
        self.run_gen()
        for f in ("CLAUDE.md", "CONTRIBUTING.md"):
            self.assertNotIn("git hooks", (self.ws / "slotwise-api" / f).read_text(), f)

    def test_non_v1_ci_and_hook_choices_get_a_todo_note(self):
        self.run_gen()
        readme = (self.ws / "slotwise-api" / "README.md").read_text()
        self.assertNotIn("TODO: CI for", readme)
        self.assertNotIn("TODO: git hooks for", readme)
        shutil.rmtree(self.ws / "slotwise-api")
        self.edit(lambda d: d["answers"]["N1"].update(value="GitLab CI"))
        self.edit(lambda d: d["answers"]["I9"].update(value="Husky + lint-staged"))
        self.run_gen()
        readme = (self.ws / "slotwise-api" / "README.md").read_text()
        self.assertIn("TODO: CI for GitLab CI", readme)
        self.assertIn("TODO: git hooks for Husky + lint-staged", readme)
        self.assertNotIn("lefthook install", (self.ws / "slotwise-api" / "Makefile").read_text())

    def test_readme_names_each_answer_nothing_is_generated_for(self):
        # #54, #55: the fixture asks for these, and nothing makes them yet; the README must not let a team assume it.
        self.run_gen()
        readme = section((self.ws / "slotwise-api" / "README.md").read_text(), "## Not generated yet")
        self.assertTrue((self.ws / "slotwise-api" / "docker-compose.yml").is_file(), "#80: Compose is generated now")
        for needle in (
            "`.env.example`",
            "`make seed` (F16)",
        ):
            self.assertIn(needle, readme, needle)
        # ADR 0030: the licence check and the performance budgets are generated now, so they are no TODO
        full = (self.ws / "slotwise-api" / "README.md").read_text()
        self.assertNotIn("licence check", readme)
        self.assertIn("## Licences", full)
        self.assertIn("## Performance budgets", full)
        self.assertNotIn("seed", (self.ws / "slotwise-infra" / "README.md").read_text(), "an infra repo has no app")
        self.assertNotIn("`.tool-versions`", readme, "mise reads the generated .tool-versions")
        # #54: the FastAPI pack measures coverage, so the API repo has its gate and no TODO for it
        self.assertNotIn("coverage gate", readme)
        ci = yaml.safe_load((self.ws / "slotwise-api" / ".github/workflows/ci.yml").read_text())
        self.assertEqual(ci["jobs"]["unit-tests"]["name"], "Unit tests and coverage gate")
        gate = json.loads((self.ws / "slotwise-api" / ".buildstrata/coverage.json").read_text())
        self.assertEqual((gate["question"], gate["min"], gate["scope"]), ("H1", 85, "logic"))

    def test_coverage_gate_follows_the_answer(self):
        """#54: a percentage makes a gate; "Not mandated" makes none, and nothing promises one."""
        self.edit(lambda d: d["answers"]["H1"].update(value="Not mandated"))
        self.run_gen()
        api = self.ws / "slotwise-api"
        self.assertFalse((api / ".buildstrata/coverage.json").exists())
        self.assertFalse((api / "scripts/check-coverage.py").exists())
        ci = yaml.safe_load((api / ".github/workflows/ci.yml").read_text())
        self.assertEqual(ci["jobs"]["unit-tests"]["name"], "Unit tests")
        make = (api / "Makefile").read_text()  # ruff's exclude still names the checker, which is harmless when it is absent
        self.assertNotIn("\ncoverage:", make)
        self.assertNotIn(" coverage\n", make)
        self.assertNotIn("coverage gate", (api / "README.md").read_text())
        shutil.rmtree(api)
        self.edit(lambda d: d["answers"]["H1"].update(value="80% line coverage"))
        self.run_gen()
        gate = json.loads((api / ".buildstrata/coverage.json").read_text())
        self.assertEqual((gate["min"], gate["scope"]), (80, "all"))
        self.assertIn("`make coverage`: run the tests with coverage; it fails below 80% of", (api / "CLAUDE.md").read_text())
        self.assertNotIn("the gate measures only", (api / "CLAUDE.md").read_text())
        self.assertEqual((api / "scripts/check-coverage.py").read_bytes(), (SCRIPTS / "check_coverage.py").read_bytes())

    def test_readme_feature_guide_names_build_feature_and_the_project_skills(self):
        self.run_gen()
        for name in REPOS:
            guide = section((self.ws / name / "README.md").read_text(), "## How we build a feature", "## Project documents")
            with self.subTest(repo=name):
                self.assertIn("`/build-feature`", guide)
                for skill in ("requirements-lifecycle", "impact-check", "project-conventions", "new-adr", "release-check"):
                    self.assertIn(f"`{skill}`", guide, skill)
                self.assertIn("`db-migration`", guide, "D3 is set in the fixture")

    def test_standard_allowlist_readme_line_names_the_infra_targets(self):
        self.run_gen()  # the fixture's J1 is the Standard allowlist
        lines = [line for line in (self.ws / "slotwise-infra" / "README.md").read_text().splitlines() if "allowlist" in line]
        self.assertEqual(len(lines), 1, lines)
        # an infra repo has no stack pack: its line names its own Makefile targets (#132)
        for word in ("empty", "`make lint`", "`make check`"):
            self.assertIn(word, lines[0])
        self.assertNotIn("allowlist", (self.ws / "slotwise-api" / "README.md").read_text(), "the pack fills it")
        shutil.rmtree(self.ws / "slotwise-infra")
        self.edit(lambda d: d["answers"]["J1"].update(value=J1_OPTIONS[0]))
        self.run_gen()
        readme = (self.ws / "slotwise-infra" / "README.md").read_text()
        self.assertNotIn("allowlist", readme)
        # the Terraform section lists its own TODOs (### Not generated yet); the repo-level list stays away
        self.assertNotIn("\n## Not generated yet", readme, "nothing else is missing for this profile")

    def test_thin_and_full_claude_md(self):
        self.run_gen()
        thin = (self.ws / "slotwise-api" / "CLAUDE.md").read_text()
        shutil.rmtree(self.ws / "slotwise-api")
        self.edit(lambda d: d["answers"]["J7"].update(value="Full detailed guide"))
        self.run_gen()
        full = (self.ws / "slotwise-api" / "CLAUDE.md").read_text()
        self.assertLess(len(thin.splitlines()), len(full.splitlines()))
        self.assertLess(len(full.splitlines()), 200)  # Anthropic's memory guidance: under about 200 lines

    def test_empty_template_file_is_written_empty(self):
        tpl = Path(self._tmp.name) / "tpl"
        (tpl / "common" / "docs" / "adr").mkdir(parents=True)
        (tpl / "common" / "docs" / "adr" / ".gitkeep").write_text("")
        (tpl / "common" / "note.md.tmpl").write_text("{{#if A5 = Nope}}x{{/if}}\n")
        report = generate.generate(self.profile, self.ws, ROOT, tpl)
        self.assertEqual((self.ws / "slotwise-api" / "docs/adr/.gitkeep").read_bytes(), b"")
        self.assertIn("docs/adr/.gitkeep", report["repos"][0]["written"])
        self.assertFalse((self.ws / "slotwise-api" / "note.md").exists())  # rendered empty: skipped, as before


SETTINGS = ".claude/settings.json"
J1_OPTIONS = [
    "Conservative (ask for everything)",
    "Standard allowlist (read/test/lint auto)",
    "Auto mode in sandbox / devcontainer",
]


def questions() -> dict:
    data = yaml.safe_load((ROOT / "data" / "questionnaire.yaml").read_text())
    return {q["id"]: q for s in data["sections"] for q in s["questions"]}


def rendered_settings(profile: dict) -> str:
    from render import render

    return render((ROOT / "templates/common" / (SETTINGS + ".tmpl")).read_text(), profile, name=SETTINGS)


def hook_commands(settings: dict) -> dict:
    return {event: [h["command"] for g in groups for h in g["hooks"]] for event, groups in settings.get("hooks", {}).items()}


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class ClaudeSetupTest(unittest.TestCase):
    """`.claude/settings.json`, hooks and agents of the shipped templates."""

    setUp = RealTemplatesTest.setUp
    run_gen = RealTemplatesTest.run_gen
    edit = RealTemplatesTest.edit

    def profile_with(self, **answers):
        data = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        for qid, value in answers.items():
            data["answers"][qid]["value"] = value
        return data

    def agents(self, name="slotwise-api"):
        return sorted(p.stem for p in (self.ws / name / ".claude/agents").glob("*.md"))

    def frontmatter(self, agent, name="slotwise-api"):
        text = (self.ws / name / ".claude/agents" / f"{agent}.md").read_text()
        head = text.split("---\n")[1]
        return yaml.safe_load(head), text

    def test_settings_json_is_valid_json_for_each_J1_option(self):
        for option in J1_OPTIONS:
            with self.subTest(option):
                settings = json.loads(rendered_settings(self.profile_with(J1=option)))
                perms = settings["permissions"]
                self.assertEqual(
                    perms["deny"], ["Read(.env)", "Read(.env.*)", "Read(!.env.example)", "Read(!.env.sample)", "Read(!.env.template)"]
                )
                escape = ["Bash(dangerouslyDisableSandbox:true)"] if option.startswith("Auto") else []
                self.assertEqual(perms["ask"], ["Bash(git push *)", *escape, "Edit(./.claude/hooks/**)", "Edit(./.claude/settings*.json)"])
                for rule in perms["allow"]:  # the built-in read-only check already runs these, and still prompts on risky forms
                    for word in ("git diff", "git log", "git status", "ls", "make"):
                        self.assertFalse(rule.startswith(f"Bash({word}"), rule)
                self.assertEqual(perms["allow"], [])
                self.assertEqual("sandbox" in settings, option.startswith("Auto"))
                if "sandbox" in settings:
                    self.assertIs(settings["sandbox"]["enabled"], True)
                self.assertNotIn("defaultMode", perms, "auto and bypassPermissions do not take effect from a project file")

    def test_standard_allowlist_is_empty_of_commands_that_need_no_rule(self):
        settings = json.loads(rendered_settings(self.profile_with(J1=J1_OPTIONS[1])))
        self.assertEqual(settings["permissions"]["allow"], [])

    def test_notification_hook_fires_only_for_prompts(self):
        settings = json.loads(rendered_settings(self.profile_with(J2=["Notify on finish"])))
        self.assertEqual(settings["hooks"]["Notification"][0]["matcher"], "idle_prompt|permission_prompt")

    def test_pre_tool_use_matcher_covers_notebooks(self):
        settings = json.loads(rendered_settings(self.profile_with(J2=["Block secrets / protected files"])))
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["matcher"], "Write|Edit|MultiEdit|NotebookEdit")

    def test_j2_hooks_only_those_chosen(self):
        j2 = questions()["J2"]["options"]
        expect = {  # option -> (event, script)
            "Format on edit": ("PostToolUse", "format.sh"),
            "Lint + typecheck on stop": ("Stop", "lint.sh"),
            "Block secrets / protected files": ("PreToolUse", "block-secrets.py"),
            "Run affected tests on stop": ("Stop", "test.sh"),
            "Notify on finish": ("Notification", "notify.sh"),
        }
        self.assertEqual(sorted(expect), sorted(j2), "update this test when J2 changes")
        for r in range(len(j2) + 1):
            for chosen in itertools.combinations(j2, r):
                with self.subTest(chosen=chosen):
                    profile = self.profile_with(J2=list(chosen)) if chosen else self.profile_with()
                    if not chosen:
                        profile["answers"].pop("J2")
                    settings = json.loads(rendered_settings(profile))
                    got = {(e, c.rsplit("/", 1)[1].rstrip('"')) for e, cmds in hook_commands(settings).items() for c in cmds}
                    self.assertEqual(got, {expect[o] for o in chosen})

    def test_hook_files_follow_j2_and_are_executable(self):
        self.edit(lambda d: d["answers"]["J2"].update(value=["Format on edit", "Notify on finish"]))
        self.edit(lambda d: d["answers"]["I9"].update(value="None"))  # Lefthook and the CI security scan also write block-secrets.py
        self.edit(lambda d: d["answers"]["N2"].update(value=["Lint + format"]))
        self.run_gen()
        hooks = self.ws / "slotwise-api/.claude/hooks"
        self.assertEqual(sorted(p.name for p in hooks.iterdir()), ["commands.sh", "format.sh", "notify.sh"])
        for name in ("format.sh", "notify.sh"):
            self.assertTrue(os.access(hooks / name, os.X_OK), name)
        self.assertFalse(os.access(hooks / "commands.sh", os.X_OK))
        self.assertEqual(sorted(p.name for p in hooks.iterdir() if p.suffix == ".py"), [], "no block-secrets.py when it is not chosen")

    def test_a_template_with_a_shebang_is_written_executable_and_one_without_is_not(self):
        tpl = Path(self._tmp.name) / "tpl"
        (tpl / "common").mkdir(parents=True)
        (tpl / "common" / "run.sh.tmpl").write_text("#!/bin/sh\necho {{project.slug}}\n")
        (tpl / "common" / "notes.txt.tmpl").write_text("not a script\n")
        for f in tpl.rglob("*.tmpl"):
            f.chmod(0o644)
        generate.generate(self.profile, self.ws, ROOT, tpl)
        self.assertTrue(os.access(self.ws / "slotwise-api/run.sh", os.X_OK))
        self.assertFalse(os.access(self.ws / "slotwise-api/notes.txt", os.X_OK))

    def test_hooks_and_settings_are_written_to_every_repo(self):
        self.run_gen()
        for name in REPOS:
            self.assertTrue((self.ws / name / SETTINGS).is_file(), name)
            json.loads((self.ws / name / SETTINGS).read_text())
            self.assertTrue(os.access(self.ws / name / ".claude/hooks/block-secrets.py", os.X_OK), name)

    def test_agents_follow_j3_and_generate_if(self):
        self.run_gen()  # the fixture: Terraform, REST, single tenant, PostgreSQL, no AI
        app_only = {"frontend-builder", "ui-design-reviewer", "qa-tester"}  # `repos` in agents/catalog.yaml
        self.assertEqual(self.agents(), sorted(set(self.profile_j3()) - app_only))
        shutil.rmtree(self.ws / "slotwise-api")
        # choose agents whose generate_if is false for this profile, and one that holds
        self.edit(lambda d: d["answers"]["J3"].update(value=["code-reviewer", "tenant-security-auditor", "ai-engineer", "eval-auditor"]))
        report = self.run_gen()
        self.assertEqual(self.agents(), ["code-reviewer"])
        skipped = report["repos"][0]["skipped"]
        for name in ("tenant-security-auditor", "ai-engineer", "eval-auditor"):
            self.assertIn(f".claude/agents/{name}.md", skipped)
        self.assertNotIn(".claude/agents/code-reviewer.md", skipped)

    def profile_j3(self):
        return yaml.safe_load(self.profile.read_text())["answers"]["J3"]["value"]

    def test_agent_that_generate_if_allows_is_written_when_chosen(self):
        self.edit(lambda d: d["answers"]["A5"].update(value="Multi-tenant (shared DB, tenant id)"))
        self.edit(lambda d: d["answers"]["J3"].update(value=["tenant-security-auditor"]))
        self.run_gen()
        self.assertEqual(self.agents(), ["tenant-security-auditor"])

    def test_agent_file_shape(self):
        self.run_gen()
        fm, text = self.frontmatter("code-reviewer")
        self.assertEqual(set(fm), {"name", "description", "tools", "model"})
        self.assertEqual(fm["name"], "code-reviewer")
        self.assertEqual(fm["model"], "sonnet")
        self.assertIn("Use ", fm["description"])
        self.assertIn("Bash", fm["tools"])
        self.assertNotIn("mcp__", fm["tools"])  # no code-intelligence MCP since ADR 0035
        self.assertIn("CLAUDE.md", text)
        self.assertIn("project-conventions", text)
        fm, _ = self.frontmatter("architect")
        self.assertEqual(fm["model"], "opus")
        fm, _ = self.frontmatter("qa-tester", "slotwise-web")
        self.assertIn("mcp__claude-in-chrome__*", fm["tools"])
        self.assertNotIn("Browser", fm["tools"])

    def test_each_repo_gets_the_agents_of_its_side(self):
        """#102: the web repo had db-reviewer, the API repo frontend-builder."""
        self.edit(lambda d: d["answers"]["J3"].update(value=["code-reviewer", "db-reviewer", "frontend-builder", "qa-tester"]))
        self.run_gen()
        self.assertEqual(self.agents("slotwise-api"), ["code-reviewer", "db-reviewer"])
        self.assertEqual(self.agents("slotwise-web"), ["code-reviewer", "frontend-builder", "qa-tester"])
        self.assertEqual(self.agents("slotwise-infra"), ["code-reviewer"])
        # a mobile-only repo builds UI too, so it gets the UI builder beside its reviewer and tester (PR #104 review)
        _, _, kinds = generate.plan_agents(yaml.safe_load(self.profile.read_text()), ROOT / "agents/catalog.yaml")
        for name in ("frontend-builder", "ui-design-reviewer", "qa-tester"):
            self.assertIn("mobile", kinds[f".claude/agents/{name}.md"], name)

    def test_agent_prompt_lists_its_checks(self):
        """#97: the prompts were one sentence."""
        self.edit(lambda d: d["answers"]["J3"].update(value=["db-reviewer", "api-contract-checker"]))
        self.run_gen()
        _, text = self.frontmatter("api-contract-checker")
        self.assertIn("Each time:\n\n1. ", text)
        self.assertIn("openapi.json", text)

    def test_single_model_drops_model_line(self):
        self.edit(lambda d: d["answers"]["J6"].update(value="Single model everywhere"))
        self.run_gen()
        self.assertTrue(self.agents())
        for agent in self.agents():
            _, text = self.frontmatter(agent)
            self.assertNotIn("model", self.frontmatter(agent)[0], agent)
            self.assertNotIn("\nmodel:", text, agent)

    def test_j3_name_missing_from_the_catalog_is_refused(self):
        self.edit(lambda d: d["answers"]["J3"].update(value=["code-reviewer", "no-such-agent"]))
        with self.assertRaises(generate.GenerateError) as cm:
            self.run_gen()
        self.assertTrue(any("no-such-agent" in p for p in cm.exception.problems))
        self.assertFalse((self.ws / "slotwise-api").exists())

    def test_j3_other_is_skipped_not_fatal(self):
        self.edit(lambda d: d["answers"]["J3"].update(value=["code-reviewer", "Other"], other="my-auditor"))
        report = self.run_gen()
        self.assertEqual(self.agents(), ["code-reviewer"])
        self.assertTrue(any("Other" in x and "my-auditor" in x for x in report["repos"][0]["skipped"]), report["repos"][0]["skipped"])

    def test_catalog_generate_if_parses(self):
        import check

        check.errors.clear()
        check.check_agents()
        self.assertEqual(check.errors, [])
        bad = Path(self._tmp.name) / "catalog.yaml"
        bad.write_text(
            "agents:\n"
            "  - {name: architect, role: r, trigger: t, model: opus, tools: Read, generate_if: 'A5 ~ x'}\n"
            "  - {name: code-reviewer, role: r, trigger: t, model: opus, tools: Read, generate_if: 'F1 = Nope'}\n"
            "  - {name: db-reviewer, role: r, trigger: t, model: opus, tools: Read}\n"
        )
        check.check_agents(bad)
        text = "\n".join(check.errors)
        check.errors.clear()
        for needle in ("architect", "code-reviewer", "db-reviewer", "qa-tester"):  # the last: a J3 option with no entry
            self.assertIn(needle, text)


N2_JOBS = {  # N2 option -> job id in ci.yml (E2E is the separate e2e.yml of the repo that holds the web app)
    "Lint + format": "lint",
    "Type check": "typecheck",
    "Unit tests + coverage gate": "unit-tests",
    "Integration tests": "integration-tests",
    "Security scan (G3)": "security",
    "Docker image build": "docker-build",
    "Migration check": "migration-check",
}
E2E_OPTION = "E2E (Playwright) smoke"
WORKFLOWS = ".github/workflows"


H11_TEXT = "Acceptance criteria pass, tests added, docs + CHANGELOG updated, browser check passed, issue linked"


def stack_message(stack: str) -> str:
    return f"set this up: no stack pack for {stack} yet"


class PackFilesTest(unittest.TestCase):
    """plan_repo with test-only packs; nothing is written to disk."""

    PROBE = "{{#if pack.test set}}{{pack.test}}{{else}}none{{/if}}\n"

    def setUp(self):
        self.profile = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        self.packs = packs.load_packs(FIXTURES / "packs")

    def plan(self, repo, templates=ROOT / "templates", packs=None):
        files, _ = generate.plan_repo(repo, self.profile, templates, "", packs=self.packs if packs is None else packs)
        return {rel: content for rel, (content, _) in files.items()}

    def apps(self):
        return {"name": "slotwise", "kind": "apps", "stack": "FastAPI + Next.js (React) + Flutter", "path": "slotwise"}

    def probe_templates(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        (Path(tmp.name) / "common").mkdir()
        (Path(tmp.name) / "common" / "probe.txt.tmpl").write_text(self.PROBE)
        return Path(tmp.name)

    def test_backend_repo_gets_pack_files(self):
        files = self.plan(self.profile["repos"][0])
        for rel in ("Dockerfile", "main.py", "tests/test_health.py"):
            self.assertIn(rel, files)
        self.assertIn("SlotWise", files["main.py"])
        self.assertNotIn("Dockerfile", self.plan(self.profile["repos"][2]))  # mobile has no pack

    def test_repo_templates_and_pack_files_see_the_pack_values(self):
        templates = self.probe_templates()
        self.assertEqual(self.plan(self.profile["repos"][0], templates)["probe.txt"], "uv run pytest\n")
        self.assertEqual(self.plan(self.profile["repos"][3], templates)["probe.txt"], "none\n")

    def test_apps_repo_has_no_tool_versions_and_says_so(self):
        """#55, I11 (the review of #66): one .tool-versions cannot hold several apps' toolchains yet."""
        files = self.plan(self.apps())  # the fixture's I11 is mise
        self.assertFalse(any(rel.endswith(".tool-versions") for rel in files))
        self.assertIn("`.tool-versions` (I11) is not generated for a repo with several apps", files["README.md"])

    def test_monorepo_pack_files_under_apps(self):
        files = self.plan(self.apps())
        self.assertIn("apps/backend/Dockerfile", files)
        self.assertIn("apps/web/Dockerfile", files)
        self.assertIn("apps/backend/main.py", files)
        self.assertNotIn("Dockerfile", files)
        self.assertNotIn("apps/mobile/Dockerfile", files)
        self.assertIn('TEST_CMD="make test"', files[".claude/hooks/commands.sh"])  # the Makefile runs it in every app
        # a pack's own files always see that pack's values, whatever the rest of the repo gets
        self.assertIn("# test: uv run pytest\n# lint: uv run ruff check\n", files["apps/backend/Dockerfile"])
        self.assertIn("# test: pnpm exec vitest run\n", files["apps/web/Dockerfile"])
        self.assertNotIn("# lint:", files["apps/web/Dockerfile"])
        self.assertEqual(self.plan(self.apps(), self.probe_templates())["probe.txt"], "none\n")  # apps: no root values

    def test_monorepo_with_one_pack_keeps_the_root_without_values(self):
        # root commands run from the repo root, the pack's project lives in apps/backend/
        only = {"fastapi": self.packs["fastapi"]}
        files = self.plan(self.apps(), packs=only)
        self.assertIn('TEST_CMD="make test"', files[".claude/hooks/commands.sh"])
        self.assertIn("backend-test:\n\tcd apps/backend && uv run pytest\n", files["Makefile"])
        self.assertIn("# test: uv run pytest\n", files["apps/backend/Dockerfile"])
        self.assertEqual(self.plan(self.apps(), self.probe_templates(), only)["probe.txt"], "none\n")

    def test_pack_file_colliding_with_a_template_is_refused(self):
        templates = self.probe_templates()
        (templates / "common" / "Dockerfile").write_text("FROM ours\n")
        with self.assertRaises(generate.GenerateError) as cm:
            self.plan(self.profile["repos"][0], templates)
        self.assertIn("two templates produce Dockerfile", str(cm.exception))


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class TemplatePackTest(unittest.TestCase):
    """A `create.kind: template` pack in a temporary plugin root: its starter is rendered like any other file."""

    STARTER = ("go.mod", "main.go", "main_test.go", ".golangci.yml", "Cargo.toml", "src/main.rs")
    REST = (".gitignore", ".dockerignore", "Dockerfile", "docs/stack-conventions.md")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name).resolve()
        self.ws, self.root = base / "ws", base / "plugin"
        self.ws.mkdir()
        for name in ("data", "defaults"):
            shutil.copytree(ROOT / name, self.root / name)
        pack = self.root / "stack-packs" / "fake"
        (pack / "files").mkdir(parents=True)
        data = yaml.safe_load((FIXTURES / "packs" / "fake" / "pack.yaml").read_text())
        data["create"] = {"kind": "template", "starter": list(self.STARTER)}
        (pack / "pack.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
        for sub in ("docs", "src"):
            (pack / "files" / sub).mkdir()
        for rel in (*self.STARTER, *self.REST):
            (pack / "files" / f"{rel}.tmpl").write_text("module app\n" if rel == "go.mod" else "package main\n")
        self.profile = self.ws / "project-profile.yaml"
        data = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        data["repos"][0]["stack"] = "Django"
        fit_backend(data["answers"], "Django")
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        self.repo = self.ws / "slotwise-api"

    def run_gen(self):
        return generate.generate(self.profile, self.ws, self.root, MINI)

    def test_template_pack_keeps_existing_app_file(self):
        mine = b"module example.com/mine\r\n"
        for name in ("go.mod", "Cargo.toml"):
            with self.subTest(name):
                shutil.rmtree(self.repo, ignore_errors=True)
                self.repo.mkdir()
                (self.repo / name).write_bytes(mine)
                for _ in range(2):  # a re-run holds the starter back too
                    report = self.run_gen()["repos"][0]
                    self.assertEqual((self.repo / name).read_bytes(), mine)
                    for rel in ("main.go", "go.mod", name):
                        self.assertEqual((self.repo / rel).exists(), rel == name, rel)
                        self.assertFalse((self.repo / f"{rel}.buildstrata-new").exists(), rel)
                    self.assertLessEqual({"go.mod", "main.go"}, set(report["skipped"]))
                    self.assertTrue((self.repo / "README.md").is_file())  # only the pack's files are held back

    def test_template_pack_holds_back_only_the_starter_of_an_existing_app(self):
        self.repo.mkdir()
        (self.repo / "go.mod").write_text("module mine\n")
        (self.repo / ".gitignore").write_text("mine\n")
        for _ in range(2):  # the files we did write must not turn the starter into ours
            report = self.run_gen()["repos"][0]
            for rel in self.REST:
                self.assertTrue((self.repo / rel).is_file(), rel)
                self.assertNotIn(rel, report["skipped"])
            for rel in ("main.go", "main_test.go", ".golangci.yml", "src/main.rs"):
                self.assertFalse((self.repo / rel).exists(), rel)
                self.assertIn(rel, report["skipped"])
            self.assertEqual((self.repo / ".gitignore").read_text(), "mine\n")
            self.assertEqual((self.repo / ".gitignore.buildstrata-new").read_text(), "package main\n")

    def test_shipped_go_and_rust_packs_hold_back_only_their_starter(self):
        cases = {
            "Gin / Echo / chi": ("go.mod", ("main.go", "internal/api/api_test.go", ".golangci.yml")),
            "Axum": ("Cargo.toml", ("Cargo.lock", "rust-toolchain.toml", "src/main.rs")),
        }
        for stack, (mine, starter) in cases.items():
            with self.subTest(stack):
                data = yaml.safe_load(self.profile.read_text())
                data["repos"][0]["stack"] = stack
                fit_backend(data["answers"], stack)
                self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
                shutil.rmtree(self.repo, ignore_errors=True)
                self.repo.mkdir()
                (self.repo / mine).write_text("mine\n")
                report = generate.generate(self.profile, self.ws, ROOT, MINI)["repos"][0]
                for rel in (".gitignore", ".dockerignore", "Dockerfile", "docs/stack-conventions.md"):
                    self.assertTrue((self.repo / rel).is_file(), rel)
                for rel in starter:
                    self.assertFalse((self.repo / rel).exists(), rel)
                self.assertLessEqual({mine, *starter}, set(report["skipped"]))

    def test_template_pack_fresh_starter_is_rendered_again_on_a_rerun(self):
        self.run_gen()
        (self.repo / "main.go").unlink()
        report = self.run_gen()["repos"][0]
        self.assertTrue((self.repo / "main.go").is_file())
        self.assertNotIn("main.go", report["skipped"])

    def test_template_pack_starter_we_wrote_is_never_held_back_or_stale(self):
        self.run_gen()
        before = {rel: (self.repo / rel).read_bytes() for rel in ("go.mod", "main.go")}
        (self.repo / "package.json").write_text("{}\n")
        for gone in (None, "go.mod"):  # without our go.mod the second app file is the only one, and it changes nothing
            with self.subTest(gone=gone):
                if gone:
                    (self.repo / gone).unlink()
                report = self.run_gen()["repos"][0]
                self.assertEqual(report["stale"], [])
                self.assertFalse({"go.mod", "main.go"} & set(report["skipped"]))
                self.assertEqual({rel: (self.repo / rel).read_bytes() for rel in before}, before)

    def test_template_pack_holds_back_only_the_part_that_has_an_app(self):
        data = yaml.safe_load(self.profile.read_text())
        data["repos"] = [{"name": "app", "kind": "apps", "stack": "Django + Next.js (React)", "path": "app"}]
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        part = self.ws / "app" / "apps" / "backend"
        part.mkdir(parents=True)
        (part / "go.mod").write_text("module mine\n")
        (self.ws / "app" / "go.mod").write_text("module root\n")  # not in the part folder
        report = self.run_gen()["repos"][0]
        self.assertFalse((part / "main.go").exists())
        self.assertIn("apps/backend/main.go", report["skipped"])
        manifest = json.loads((self.ws / "app" / ".buildstrata/manifest.json").read_text())
        self.assertEqual(manifest["starters"], {"apps/backend/": {"fake": "held"}})

    def set_starter(self, *globs):
        """What a later release of the pack does to `create.starter`; no globs leaves the key out."""
        path = self.root / "stack-packs" / "fake" / "pack.yaml"
        data = yaml.safe_load(path.read_text())
        data["create"] = {"kind": "template", **({"starter": list(globs)} if globs else {})}
        path.write_text(yaml.safe_dump(data, sort_keys=False))

    def manifest(self):
        return json.loads((self.repo / ".buildstrata/manifest.json").read_text())

    def drop_record(self):
        """A manifest written before the record existed."""
        data = self.manifest()
        del data["starters"]
        (self.repo / ".buildstrata/manifest.json").write_text(json.dumps(data))

    def test_a_held_starter_stays_held_when_a_later_pack_widens_it(self):
        self.repo.mkdir()
        (self.repo / "go.mod").write_text("module mine\n")
        self.run_gen()
        self.assertEqual(self.manifest()["starters"], {"": {"fake": "held"}})
        self.set_starter(*self.STARTER, ".gitignore")  # a file we did write beside their app is now app code
        for gone in (None, "go.mod"):  # nor does removing their app file decide again
            with self.subTest(gone=gone):
                if gone:
                    (self.repo / gone).unlink()
                report = self.run_gen()["repos"][0]
                for rel in ("go.mod", "main.go", "main_test.go", "src/main.rs"):
                    self.assertEqual((self.repo / rel).exists(), rel == "go.mod" and not gone, rel)
                self.assertIn("main.go", report["skipped"])
                self.assertEqual(report["stale"], [])  # what we wrote before stays ours
                self.assertIn(".gitignore", report["written"])
                self.assertEqual(self.manifest()["starters"], {"": {"fake": "held"}})

    def test_a_written_starter_stays_ours_when_a_later_pack_changes_it(self):
        self.run_gen()
        self.assertEqual(self.manifest()["starters"], {"": {"fake": "written"}})
        (self.repo / "package.json").write_text("{}\n")
        for globs in (("new.go",), (*self.STARTER, "new.go")):  # narrowed to a file we never wrote, then widened
            with self.subTest(globs=globs):
                self.set_starter(*globs)
                (self.root / "stack-packs" / "fake" / "files" / "new.go.tmpl").write_text("package main\n")
                (self.repo / "new.go").unlink(missing_ok=True)
                report = self.run_gen()["repos"][0]
                self.assertTrue((self.repo / "new.go").is_file())
                self.assertNotIn("new.go", report["skipped"])
                self.assertEqual(self.manifest()["starters"], {"": {"fake": "written"}})

    def test_a_manifest_with_no_record_is_decided_as_before_and_gains_it(self):
        for mine, record in ((None, "written"), ("go.mod", "held")):
            with self.subTest(record):
                shutil.rmtree(self.repo, ignore_errors=True)
                self.repo.mkdir()
                if mine:
                    (self.repo / mine).write_text("module mine\n")
                self.run_gen()
                self.drop_record()
                report = self.run_gen()["repos"][0]
                self.assertEqual((self.repo / "main.go").is_file(), record == "written")
                self.assertEqual("main.go" in report["skipped"], record == "held")
                self.assertEqual(self.manifest()["starters"], {"": {"fake": record}})

    def test_a_bad_record_is_a_problem_before_writing(self):
        self.run_gen()
        for bad in ([], {"": "held"}, {"": {"fake": "writen"}}):
            with self.subTest(bad=bad):
                data = self.manifest() | {"starters": bad}
                (self.repo / ".buildstrata/manifest.json").write_text(json.dumps(data))
                before = tree(self.ws)
                with self.assertRaises(generate.GenerateError) as cm:
                    self.run_gen()
                self.assertIn("manifest.json", str(cm.exception))
                self.assertEqual(tree(self.ws), before)

    def test_template_pack_with_no_starter_is_held_back_whole(self):
        self.set_starter()
        self.repo.mkdir()
        (self.repo / "go.mod").write_text("module mine\n")
        report = self.run_gen()["repos"][0]
        for rel in (*self.STARTER, *self.REST):
            self.assertEqual((self.repo / rel).exists(), rel == "go.mod", rel)
            self.assertIn(rel, report["skipped"])
        self.assertTrue((self.repo / "README.md").is_file())

    def test_template_pack_keeps_edited_starter_file(self):
        self.run_gen()
        mine = "package main\n\n// mine\n"
        (self.repo / "main.go").write_text(mine)
        self.run_gen()
        self.assertEqual((self.repo / "main.go").read_text(), mine)
        self.assertEqual((self.repo / "main.go.buildstrata-new").read_text(), "package main\n")


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class GeneratePacksTest(unittest.TestCase):
    setUp = RealTemplatesTest.setUp
    run_gen = RealTemplatesTest.run_gen

    def test_generate_loads_the_shipped_packs_with_the_stack_options(self):
        with mock.patch.object(generate, "load_packs", wraps=generate.load_packs) as load:
            self.run_gen()
        root, options = load.call_args.args
        self.assertEqual(root, ROOT / "stack-packs")
        self.assertLessEqual({"FastAPI", "Next.js (React)"}, options)

    edit = RealTemplatesTest.edit

    def test_batch_3_pack_files_render(self):
        starters = {
            "Gin / Echo / chi": ("go.mod", "main.go", "internal/api/api.go", "internal/api/api_test.go", ".golangci.yml"),
            "Axum": ("Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "src/main.rs"),
        }
        repo = self.ws / "slotwise-api"
        for stack, starter in starters.items():
            with self.subTest(stack):

                def one_repo(d, stack=stack):
                    d["repos"] = d["repos"][:1]
                    d["repos"][0]["stack"] = stack
                    fit_backend(d["answers"], stack)

                shutil.rmtree(repo, ignore_errors=True)
                self.edit(one_repo)
                self.run_gen()
                text = {}
                for rel in starter + ("Dockerfile", ".dockerignore", ".gitignore", "docs/stack-conventions.md"):
                    self.assertTrue((repo / rel).is_file(), rel)
                    text[rel] = (repo / rel).read_text()
                    self.assertNotIn("{{", text[rel], rel)
                self.assertIn("**/*.pem\n**/*.key\n", text[".dockerignore"])
                if stack == "Axum":
                    self.assertIn('channel = "1.100.1"', text["rust-toolchain.toml"])
                    self.assertIn("FROM rust:1.100.1-slim", text["Dockerfile"])
                else:
                    doc = text["docs/stack-conventions.md"]
                    for word in ("Gin", "Echo", "chi", "an ADR", ".golangci.yml"):
                        self.assertRegex(doc, rf"(?<!\w){re.escape(word)}(?!\w)")

    def test_a_bad_pack_is_a_generate_error_before_any_write(self):
        with mock.patch.object(generate, "load_packs", side_effect=packs.PackError(["x/pack.yaml: broken"])):
            with self.assertRaises(generate.GenerateError) as cm:
                self.run_gen()
        self.assertEqual(cm.exception.problems, ["x/pack.yaml: broken"])
        self.assertFalse((self.ws / "slotwise-api").exists())


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class CiTemplatesTest(unittest.TestCase):
    """CI workflows, Lefthook and the `.github/` templates of the shipped templates."""

    setUp = RealTemplatesTest.setUp
    run_gen = RealTemplatesTest.run_gen
    edit = RealTemplatesTest.edit

    def gen(self, **answers):
        """Generate with N2/N1/I9/... replaced; a value of None removes the answer."""

        def fn(d):
            for qid, value in answers.items():
                if value is None:
                    d["answers"].pop(qid, None)
                else:
                    d["answers"][qid]["value"] = value

        self.edit(fn)
        self.run_gen()

    def apps(self, *extra_repos):
        repos = [{"name": "slotwise", "kind": "apps", "stack": "FastAPI + Next.js (React) + Flutter", "path": "slotwise"}]
        self.edit(lambda d: d.update(repos=repos + list(extra_repos)))

    def wf(self, name, repo="slotwise-api"):
        return yaml.safe_load((self.ws / repo / WORKFLOWS / name).read_text())

    def jobs(self, repo="slotwise-api"):
        return set(self.wf("ci.yml", repo)["jobs"])

    def has(self, rel, repo="slotwise-api"):
        return (self.ws / repo / rel).is_file()

    # ---- ci.yml

    def test_ci_has_one_job_per_n2_choice_and_least_privilege(self):
        self.run_gen()
        ci = self.wf("ci.yml")
        self.assertEqual(ci["permissions"], {"contents": "read"})
        # N2 minus E2E (the web repo's), and the jobs other answers add (G6, H10)
        self.assertEqual(set(ci["jobs"]) - set(ANSWER_JOBS), {"lint", "typecheck", "unit-tests", "security"})
        self.assertIn("pull_request", ci[True])  # PyYAML reads the key `on` as True

    def test_each_n2_choice_gives_its_job_and_no_choice_gives_no_file(self):
        for option, job in N2_JOBS.items():
            with self.subTest(option):
                shutil.rmtree(self.ws / "slotwise-api", ignore_errors=True)
                self.gen(N2=[option])
                self.assertEqual(self.jobs() - set(ANSWER_JOBS), {job})
        shutil.rmtree(self.ws / "slotwise-api")
        self.gen(N2=[E2E_OPTION])  # a ci.yml with no job is not valid, so it is not written
        self.assertFalse(self.has(f"{WORKFLOWS}/ci.yml"))
        self.assertFalse(self.has(f"{WORKFLOWS}/e2e.yml"))

    def test_actions_are_pinned_by_full_sha_in_every_workflow(self):
        self.run_gen()
        for repo in REPOS:
            for f in (self.ws / repo / WORKFLOWS).glob("*.yml"):
                uses = [line.split("uses:")[1].strip() for line in f.read_text().splitlines() if "uses:" in line]
                for u in uses:
                    with self.subTest(repo=repo, file=f.name, uses=u):
                        # a reusable workflow of this repo (deploy.yml, ADR 0026) is the one unpinned `uses:`
                        if not u.startswith("./.github/workflows/"):
                            self.assertRegex(u, r"^[\w.-]+/[\w.-]+@[0-9a-f]{40} # v\d+\.\d+\.\d+$")
                self.assertEqual(yaml.safe_load(f.read_text())["permissions"], {"contents": "read"})

    def test_infra_ci_has_no_stack_placeholder_and_packs_fill_the_jobs(self):
        self.run_gen()
        # an infra repo has its own checks (infra.yml), so its CI has no placeholder that fails (#132)
        ci = self.wf("ci.yml", "slotwise-infra")
        for job, body in ci["jobs"].items():
            with self.subTest(repo="slotwise-infra", job=job):
                self.assertFalse([s for s in body["steps"] if "MESSAGE" in s.get("env", {})])
        self.assertNotIn(stack_message("Terraform"), (self.ws / "slotwise-infra" / WORKFLOWS / "ci.yml").read_text())
        # the Flutter pack serves the mobile repo: its jobs install the pinned SDK and run its commands
        runs = {job: [s.get("run", "") for s in body["steps"]] for job, body in self.wf("ci.yml", "slotwise-mobile")["jobs"].items()}
        for job in ("lint", "typecheck", "unit-tests"):
            with self.subTest(repo="slotwise-mobile", job=job):
                self.assertNotIn("exit 1", "".join(runs[job]))
                self.assertTrue(any("github.com/flutter/flutter.git" in r for r in runs[job]))
        self.assertIn("flutter analyze\n", runs["lint"])
        self.assertIn("flutter test --coverage\n", runs["unit-tests"])

    def test_stack_text_cannot_reach_a_shell_line_or_break_the_yaml(self):
        nasty = 'Evil "q" \\ $(touch pwned) `id` \u2603 #x'
        self.edit(lambda d: d["repos"][0].update(stack=nasty))
        self.run_gen()
        text = (self.ws / "slotwise-api" / WORKFLOWS / "ci.yml").read_text()
        ci = yaml.safe_load(text)
        for body in ci["jobs"].values():
            for step in body["steps"]:
                if "MESSAGE" in step.get("env", {}):
                    self.assertEqual(step["env"]["MESSAGE"], stack_message(nasty))
                    self.assertNotIn("pwned", step["run"])
        for line in text.splitlines():
            if "MESSAGE:" not in line and (line.strip().startswith("run:") or line.startswith("          ")):  # run lines, `run: |` blocks
                self.assertNotIn("pwned", line)

    def test_lint_and_secret_scan_run_for_real_without_a_stack(self):
        self.run_gen()
        ci = self.wf("ci.yml")
        lint_runs = "\n".join(s.get("run", "") for s in ci["jobs"]["lint"]["steps"])
        self.assertIn("json", lint_runs)  # a real check that needs no stack
        sec_runs = "\n".join(s.get("run", "") for s in ci["jobs"]["security"]["steps"])
        self.assertIn(".claude/hooks/block-secrets.py", sec_runs)  # the same script Lefthook runs
        self.assertIn("git ls-files", sec_runs)

    def test_actionlint_accepts_every_generated_workflow(self):
        if shutil.which("actionlint") is None:
            self.skipTest("actionlint is not installed")
        self.run_gen()
        for repo in REPOS:
            p = subprocess.run(["actionlint"], cwd=self.ws / repo, capture_output=True, text=True)
            self.assertEqual((p.returncode, p.stdout), (0, ""), repo)

    def test_ci_absent_for_other_n1_with_readme_note(self):
        self.gen(N1="GitLab CI")
        for repo in REPOS:
            self.assertFalse((self.ws / repo / ".github/workflows").exists(), repo)  # neither ci.yml nor e2e.yml
        self.assertIn("TODO: CI for GitLab CI", (self.ws / "slotwise-api/README.md").read_text())

    def test_workflow_yaml_parses(self):
        self.run_gen()
        found = 0
        for repo in REPOS:
            for f in sorted((self.ws / repo / ".github").rglob("*.yml")):
                found += 1
                with self.subTest(file=f"{repo}/{f.relative_to(self.ws / repo)}"):
                    self.assertIsInstance(yaml.safe_load(f.read_text()), dict)
        self.assertGreater(found, 4)

    def test_push_branches_follow_i1(self):
        self.run_gen()  # GitHub Flow
        for repo, name in (("slotwise-api", "ci.yml"), ("slotwise-web", "e2e.yml")):
            self.assertEqual(self.wf(name, repo)[True]["push"]["branches"], ["main"], name)
        for flow, want in (("Trunk-based", ["main"]), ("GitFlow", ["main", "develop"])):
            with self.subTest(flow):
                shutil.rmtree(self.ws / "slotwise-api")
                shutil.rmtree(self.ws / "slotwise-web")
                self.gen(I1=flow)
                for repo, name in (("slotwise-api", "ci.yml"), ("slotwise-web", "e2e.yml")):
                    self.assertEqual(self.wf(name, repo)[True]["push"]["branches"], want, name)

    # ---- E2E placement: the repo that holds the web app

    def e2e_repos(self):
        return sorted(r for r in (p.name for p in self.ws.iterdir() if (p / ".git").is_dir()) if self.has(f"{WORKFLOWS}/e2e.yml", r))

    def test_e2e_goes_to_the_web_repo_only_in_a_multi_repo_project(self):
        self.run_gen()
        self.assertEqual(self.e2e_repos(), ["slotwise-web"])
        e2e = self.wf("e2e.yml", "slotwise-web")
        self.assertEqual(e2e["permissions"], {"contents": "read"})
        self.assertEqual(set(e2e["jobs"]), {"e2e"})
        steps = [s.get("run", "").strip() for s in e2e["jobs"]["e2e"]["steps"]]
        browser = steps.index("pnpm exec playwright install --with-deps --only-shell chromium")
        self.assertLess(browser, steps.index("pnpm exec playwright test"))
        self.assertNotIn("e2e", self.jobs("slotwise-web"))
        self.assertTrue(self.has(f"{WORKFLOWS}/ci.yml", "slotwise-api"))  # the other repos keep their ci.yml

    def test_e2e_in_an_apps_repo_that_has_a_web_part_at_the_repo_root(self):
        self.apps()
        self.run_gen()
        self.assertEqual(self.e2e_repos(), ["slotwise"])
        self.assertFalse(any((self.ws / "slotwise/apps").rglob(".github")))
        self.assertTrue(self.has(f"{WORKFLOWS}/ci.yml", "slotwise"))

    def test_hybrid_puts_e2e_in_the_apps_repo_not_the_infra_repo(self):
        self.apps({"name": "slotwise-infra", "kind": "infra", "stack": "Terraform", "path": "slotwise-infra"})
        self.run_gen()
        self.assertEqual(self.e2e_repos(), ["slotwise"])

    def test_no_e2e_in_an_apps_repo_without_a_web_part(self):
        self.apps()
        self.edit(lambda d: d["answers"]["C1"].update(value="No"))
        self.edit(lambda d: [d["answers"].pop(k) for k in [k for k in d["answers"] if k[0] == "C" and k not in ("C1", "C7")]])
        self.edit(lambda d: d["answers"]["I4"].update(value="uv"))  # no JavaScript part left for pnpm (I4 option_if)
        self.run_gen()
        self.assertEqual(self.e2e_repos(), [])
        self.assertTrue(self.has(f"{WORKFLOWS}/ci.yml", "slotwise"))

    def test_no_e2e_without_the_n2_choice_or_github_actions(self):
        self.gen(N2=[o for o in N2_JOBS if o != "Docker image build"])
        self.assertEqual(self.e2e_repos(), [])
        shutil.rmtree(self.ws / "slotwise-web")
        self.gen(N1="Jenkins")
        self.assertEqual(self.e2e_repos(), [])

    # ---- the secret scan is one file, written when anything runs it

    def test_block_secrets_is_written_when_any_of_its_three_users_needs_it(self):
        no_n2 = [o for o in N2_JOBS if not o.startswith("Security")] + [E2E_OPTION]
        base = {"J2": ["Format on edit"], "I9": "None", "N2": no_n2}
        cases = [
            ({}, False),
            ({"J2": ["Format on edit", "Block secrets / protected files"]}, True),
            ({"I9": "Lefthook (format, lint, secret scan)"}, True),
            ({"N2": no_n2 + ["Security scan (G3)"]}, True),
        ]
        for change, want in cases:
            with self.subTest(change=change):
                shutil.rmtree(self.ws / "slotwise-api", ignore_errors=True)
                self.gen(**{**base, **change})
                self.assertEqual(self.has(".claude/hooks/block-secrets.py"), want)

    def test_block_secrets_is_not_in_settings_when_only_ci_or_lefthook_use_it(self):
        self.gen(J2=["Format on edit"])
        self.assertTrue(self.has(".claude/hooks/block-secrets.py"))
        self.assertNotIn("block-secrets", (self.ws / "slotwise-api/.claude/settings.json").read_text())

    # ---- Lefthook

    def test_lefthook_config_runs_format_lint_and_the_same_secret_scan(self):
        self.run_gen()
        cfg = yaml.safe_load((self.ws / "slotwise-api/lefthook.yml").read_text())
        jobs = {j["name"]: j for j in cfg["pre-commit"]["jobs"]}
        self.assertEqual(list(jobs), ["format", "lint", "secret-scan"])
        self.assertEqual(jobs["secret-scan"]["run"], "python3 -I .claude/hooks/block-secrets.py -- {staged_files}")
        self.assertEqual(cfg["min_version"], "1.10.0")
        self.assertIn("lefthook install", (self.ws / "slotwise-api/mise.toml").read_text())  # ./setup runs it

    def test_lefthook_config_validates_and_blocks_a_staged_secret(self):
        if shutil.which("lefthook") is None:
            self.skipTest("lefthook is not installed")
        self.run_gen()
        v = subprocess.run(["lefthook", "validate"], cwd=self.ws / "slotwise-api", capture_output=True, text=True)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        repo = self.ws / "slotwise-infra"  # no pack: its format and lint jobs need no app to commit in
        v = subprocess.run(["lefthook", "validate"], cwd=repo, capture_output=True, text=True)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull}
        sh = lambda *a: subprocess.run(a, cwd=repo, capture_output=True, text=True, env=env)  # noqa: E731
        sh("git", "config", "user.email", "t@example.com")
        sh("git", "config", "user.name", "t")
        sh("lefthook", "install")
        (repo / "leak.txt").write_text("k = AKIA" + "IOSFODNN7EXAMPLE\n")
        sh("git", "add", "leak.txt")
        blocked = sh("git", "commit", "-m", "chore: x")
        self.assertNotEqual(blocked.returncode, 0, blocked.stdout)
        self.assertIn("aws access key id", blocked.stdout + blocked.stderr)
        sh("git", "reset", "-q")
        (repo / "ok.txt").write_text("fine\n")
        sh("git", "add", "ok.txt")
        free_form = sh("git", "commit", "-m", "y")  # I2 = Conventional Commits: the commit-msg job (#96)
        self.assertNotEqual(free_form.returncode, 0, free_form.stdout)
        self.assertIn("type(scope): summary", free_form.stdout + free_form.stderr)
        self.assertEqual(sh("git", "commit", "-m", "chore: y").returncode, 0)

    def test_no_lefthook_file_for_other_choices(self):
        for choice in ("Husky + lint-staged", "pre-commit (Python)", "None"):
            with self.subTest(choice):
                shutil.rmtree(self.ws / "slotwise-api", ignore_errors=True)
                self.gen(I9=choice)
                self.assertFalse(self.has("lefthook.yml"))

    # ---- pull request and issue templates

    def pr(self):
        return (self.ws / "slotwise-api/.github/pull_request_template.md").read_text()

    def test_pr_template_has_the_h9_headings_and_no_dod_without_h11(self):
        self.edit(lambda d: d["answers"].pop("H11", None))
        self.run_gen()
        text = self.pr()
        for heading in ("## Summary", "## Evidence", "## Merge danger"):
            self.assertIn(heading, text)
        self.assertNotIn("Definition of done", text)  # the H11 guard keeps a profile without it rendering

    def test_pr_template_prints_the_definition_of_done_when_h11_is_answered(self):
        self.edit(lambda d: d["answers"].update(H11={"value": H11_TEXT, "source": "default"}))
        self.run_gen()
        self.assertIn("Definition of done", self.pr())
        self.assertIn(H11_TEXT, self.pr())

    def test_pr_template_follows_h9(self):
        self.gen(H9="Repo PR template only")
        text = self.pr()
        self.assertIn("## Summary", text)
        self.assertNotIn("## Merge danger", text)
        shutil.rmtree(self.ws / "slotwise-api")
        self.gen(H9="Free-form")
        self.assertFalse(self.has(".github/pull_request_template.md"))

    def test_issue_templates_only_for_github_issues(self):
        self.run_gen()
        found = sorted(p.name for p in (self.ws / "slotwise-api/.github/ISSUE_TEMPLATE").iterdir())
        self.assertEqual(found, ["bug.yml", "config.yml", "feature.yml", "task.yml"])
        for name in ("bug.yml", "feature.yml", "task.yml"):
            form = yaml.safe_load((self.ws / "slotwise-api/.github/ISSUE_TEMPLATE" / name).read_text())
            self.assertTrue({"name", "description", "body"} <= set(form), name)
            self.assertTrue(all("type" in b for b in form["body"]), name)
        self.assertIn("requirement", (self.ws / "slotwise-api/.github/ISSUE_TEMPLATE/task.yml").read_text().lower())
        labels = {
            n: yaml.safe_load((self.ws / "slotwise-api/.github/ISSUE_TEMPLATE" / n).read_text()).get("labels")
            for n in ("bug.yml", "feature.yml", "task.yml")
        }
        self.assertEqual(labels, {"bug.yml": ["bug"], "feature.yml": ["enhancement"], "task.yml": None})  # GitHub's default labels only
        for tracker in ("Linear", "Jira"):
            with self.subTest(tracker):
                shutil.rmtree(self.ws / "slotwise-api")
                self.gen(I5=tracker)
                self.assertFalse((self.ws / "slotwise-api/.github/ISSUE_TEMPLATE").exists())
                self.assertTrue(self.has(".github/pull_request_template.md"))


PACK_REPOS = {"slotwise-api": "fastapi", "slotwise-web": "nextjs"}
HEALTH_FILES = {  # pack -> the generated files that must name its health path
    "fastapi": ("app/health.py", "tests/test_health.py"),
    "nestjs": ("test/app.e2e-spec.ts",),  # src/health/ serves it; the Dockerfile check covers the path
    "nextjs": ("tests/healthz.test.ts",),  # the route's path is its folder, checked below
    "django": ("apps/common/urls.py", "apps/common/tests/test_health.py"),
    "rails": ("test/integration/health_test.rb",),
    "spring-boot": (),  # the actuator serves it; the Dockerfile and README checks cover the path
    "spring-boot-kotlin": (),
    "react-vite": (),  # the page itself
    "vue-vite": (),  # vite.config.ts serves it in development, nginx.conf in the image
    "go": ("internal/api/api.go", "internal/api/api_test.go"),
    "rust": ("src/app.rs",),
    "fastify": ("src/health/routes.ts", "src/app.test.ts"),
    "sveltekit": ("e2e/smoke.spec.ts",),  # the route's path is its folder, checked below
    "nuxt": ("e2e/smoke.spec.ts",),  # the route's path is its file name, checked below
    "angular": ("e2e/smoke.spec.ts",),  # public/healthz in development, nginx.conf in the image
    "aspnet-core": ("src/Api/Program.cs", "tests/Api.Tests/HealthTests.cs"),
    "laravel": ("routes/api.php", "tests/Feature/HealthTest.php"),
    "shopify-app": (),  # the route's path is its file name, checked below
}
WEB_PACKS = ("nextjs", "react-vite", "vue-vite", "sveltekit", "nuxt", "angular")
MOBILE_PACKS = ("expo", "flutter", "native-mobile")  # no health endpoint, no Dockerfile: they run on a device
ANSWERS_MARK = "# ---- From your answers ----"
ANSWER_JOBS = {"licences": "G6", "bundle-size": "H10"}  # ci.yml jobs that an answer other than N2 adds (ADR 0030)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class UnfinishedAppCiTest(unittest.TestCase):
    """#122: in CI an app that is not created yet is skipped with a warning, and the other apps are checked."""

    def test_each_step_of_a_generators_app_waits_for_the_app(self):
        packs = generate.load_stack_packs(ROOT)
        served = [(packs["django"], "apps/backend/"), (packs["nextjs"], "apps/web/"), (packs["go"], "apps/mobile/")]
        answers = {"F11": {"value": "Dockerfile per app"}}
        values = generate.apps_ci_values(served, {"answers": answers}, ROOT / "templates", answers)
        steps = yaml.safe_load(values["pack.apps_ci_setup"])
        for prefix, manifest in (("apps/backend", "pyproject.toml"), ("apps/web", "package.json")):
            found = f"hashFiles('{prefix}/{manifest}')"
            self.assertTrue([s for s in steps if s.get("if") == f"${{{{ {found} != '' }}}}"], prefix)
            warns = [s for s in steps if s.get("if") == f"${{{{ {found} == '' }}}}"]
            self.assertEqual(len(warns), 1)
            self.assertIn("::warning", warns[0]["run"])
            self.assertIn("/buildstrata:bootstrap", warns[0]["run"])
        self.assertTrue(all("if" not in s for s in steps if "setup-go" in str(s)))  # generate.py writes the Go starter
        self.assertIn("if [ -f apps/web/package.json ]; then docker build apps/web; else echo", values["pack.apps_docker"])
        self.assertIn("\n          docker build apps/mobile", values["pack.apps_docker"])
        browser = next(s for s in yaml.safe_load(values["pack.apps_e2e_setup"]) if s.get("name") == "Install the browser")
        self.assertIn("apps/web/package.json", browser["if"])


class ShippedPacksTest(unittest.TestCase):
    """The shipped templates and stack-packs/, one backend or web repo per pack."""

    setUp = RealTemplatesTest.setUp
    run_gen = RealTemplatesTest.run_gen
    edit = RealTemplatesTest.edit

    def packs(self):
        return packs.load_packs(ROOT / "stack-packs")

    def plan(self, pack, **answers):
        """{relpath: content} for a repo of `pack`'s first stack, with every N2 job asked for."""
        data = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        data["answers"]["N2"]["value"] = list(N2_JOBS) + [E2E_OPTION]
        # A pack that shares its stack with another is picked by its `when` (packs.pack_for): answer its first
        # alternative (A12 = Shopify app: a multi-choice answer is a list).
        questions = {q["id"]: q for q in load_questions(ROOT / "data" / "questionnaire.yaml")}
        for qid, op, value in conditions.parse(pack["when"])[0] if "when" in pack else []:
            if op == "=":  # `=` means the answer starts with the value: take the option it names
                option = next(o for o in questions[qid].get("options", []) if o.lower().startswith(value.lower()))
                answers.setdefault(qid, [option] if questions[qid].get("type") == "multi" else option)
        for qid, value in answers.items():
            data["answers"].setdefault(qid, dict(data["answers"]["D3"]))["value"] = value  # D3 gives an answer's shape
        stack = pack["matches"][0]
        kind = "web" if pack["id"] in (*WEB_PACKS, "shopify-app") else "mobile" if pack["id"] in MOBILE_PACKS else "backend"
        repo = {"name": "slotwise-x", "kind": kind, "stack": stack, "path": "slotwise-x"}
        files, _ = generate.plan_repo(repo, data, ROOT / "templates", "", packs=self.packs())
        return {rel: content for rel, (content, _) in files.items()}

    def test_env_example_lists_what_the_starter_reads(self):
        """#55, D17: each pack's .env.example names the variables its starter reads, with local values only."""
        packs = self.packs()
        port = {name: packs[name]["health"]["port"] for name in packs if "health" in packs[name]}
        reads = {
            "nestjs": [f"PORT={port['nestjs']}"],
            "nextjs": [f"PORT={port['nextjs']}", "API_PROXY_TARGET=http://127.0.0.1:8000"],
            "go": [f"PORT={port['go']}", "RATE_LIMIT_PER_MINUTE=100"],  # G7 (#100)
            "rust": [f"PORT={port['rust']}", "RATE_LIMIT_PER_MINUTE=100"],  # G7 (#100)
            "spring-boot": [f"PORT={port['spring-boot']}", "API_DOCS_ENABLED=true"],
            "rails": [f"PORT={port['rails']}", "RAILS_MAX_THREADS=3", "API_DOCS_ENABLED=true", "SECRET_KEY_BASE="],
            "django": [
                f"PORT={port['django']}",
                "DJANGO_SECRET_KEY=",
                "DJANGO_ALLOWED_HOSTS=",
                "AWS_STORAGE_BUCKET_NAME=",  # the test profile answers D10 = S3; DEV_ADMIN_* only with D18 = Yes
                "AWS_S3_ENDPOINT_URL=",
            ],
            "fastapi": [
                f"PORT={port['fastapi']}",
                "RATE_LIMIT=100/minute",
                "RATE_LIMIT_STORAGE_URL=memory://",
            ],  # API_DOCS_ENABLED commented out (#105)
            "react-vite": [],
            "vue-vite": [],
            "fastify": [f"PORT={port['fastify']}"],
            "aspnet-core": [f"PORT={port['aspnet-core']}"],
            "laravel": [
                "APP_NAME=App",
                "APP_ENV=local",
                "APP_KEY=",  # php artisan key:generate
                "APP_DEBUG=true",
                f"PORT={port['laravel']}",
                "CACHE_STORE=file",
                "QUEUE_CONNECTION=database",
                "API_DOCS_ENABLED=false",
                "RATE_LIMIT_PER_MINUTE=120",
            ],
            "spring-boot-kotlin": [f"PORT={port['spring-boot-kotlin']}", "API_DOCS_ENABLED=true"],
            "sveltekit": ["API_PROXY_TARGET=http://127.0.0.1:8000"],  # #103: the server forwards /api to it
            "nuxt": ["API_PROXY_TARGET=http://127.0.0.1:8000"],  # #103: the server forwards /api to it
            "angular": [],
            "expo": ["EXPO_PUBLIC_API_URL=http://localhost:8000"],  # Expo inlines EXPO_PUBLIC_* into the bundle
            "flutter": ["API_URL=http://localhost:8000"],  # flutter run --dart-define-from-file=.env
            "native-mobile": ["API_URL="],  # empty: the emulator's and the simulator's own address of the computer
            "shopify-app": ["SHOPIFY_API_KEY=", "SHOPIFY_API_SECRET=", "SHOPIFY_APP_URL=", "SCOPES=", f"PORT={port['shopify-app']}"],
        }
        self.assertEqual(set(reads), set(packs))
        for name, pack in packs.items():
            with self.subTest(pack=name):
                files = self.plan(pack)
                text = files[".env.example"]
                if name not in MOBILE_PACKS:  # Expo and Flutter read .env themselves
                    self.assertTrue(text.startswith("# The environment variables this app reads"))
                    self.assertIn("set -a; . ./.env; set +a", text)  # nothing loads .env by itself (the review of #69)
                starter = text.partition(ANSWERS_MARK)[0]  # the answers' block below it has its own tests
                assigned = [line for line in starter.splitlines() if line and not line.startswith("#")]
                self.assertEqual(assigned, reads[name])
                if not reads[name]:
                    self.assertIn("# This app reads none yet.", text)
                secret = re.compile(r"(KEY|SECRET|TOKEN|PASSWORD|DSN)(_BASE)?=")
                for line in assigned:  # names and local values only: no secret ever has a value here
                    # a number, a word (true, info, file...), a rate, an in-memory store or a URL on this machine
                    self.assertRegex(
                        line, r"^[A-Z][A-Z0-9_]*=(\d+|[A-Za-z][A-Za-z0-9_-]*|\d+/[a-z]+|memory://|http://(localhost|127\.0\.0\.1):\d+|)$"
                    )
                    if secret.search(line):
                        self.assertTrue(line.endswith("="), f"{line}: a secret is left empty here")
                ignored = files[".gitignore"].splitlines()  # .env stays out of git, the example goes in
                self.assertIn(".env", ignored)
                self.assertIn("!.env.example", ignored)
                if name not in MOBILE_PACKS:  # a phone app's dev command reads .env however the backend is configured
                    self.assertNotIn(".env.example", self.plan(pack, D17="Plain environment variables"))

    def test_env_example_adds_what_the_answers_imply(self):
        """#55, D17, ADR 0016: under the starter's lines, the variables the answers imply, server side for a backend,
        with the bundler's prefix for a browser part, local values only."""
        packs = self.packs()
        rich = dict(
            D3="PostgreSQL",
            D7="Clerk",
            D11="Stripe",
            AI2="Claude (Anthropic API)",
            AI1="LLM features (drafting, summaries, classification)",
            L4="PostHog",
        )
        secret = re.compile(r"(KEY|SECRET|TOKEN|DSN|SALT|CREDENTIALS|CONNECTION_STRING)(_ID)?$")
        for name, pack in packs.items():
            with self.subTest(pack=name):
                text = self.plan(pack, **rich)[".env.example"]
                if name in MOBILE_PACKS:  # data/env-vars.yaml has server and browser groups only
                    self.assertNotIn(ANSWERS_MARK, text)
                    continue
                if name in ("shopify-app", "angular"):  # a web part with no build-time env prefix: no group applies yet
                    self.assertNotIn(ANSWERS_MARK, text)
                    continue
                self.assertIn(ANSWERS_MARK, text)
                names = [line.partition("=")[0] for line in text.splitlines() if line and not line.startswith("#")]
                self.assertEqual(len(names), len(set(names)), "a name is written twice")
                for line in text.partition(ANSWERS_MARK)[2].splitlines():
                    if not line or line.startswith("#"):
                        continue
                    key, _, value = line.partition("=")
                    self.assertRegex(key, r"^[A-Z][A-Z0-9_]*$")
                    if secret.search(key) and not key.endswith(("KEY_ID", "CLIENT_ID")):
                        self.assertEqual(value, "", f"{key} must be empty: no secret has a value here")
                    if "://" in value and "@" in value:  # credentials in a URL only for a local service
                        self.assertRegex(value, r"@localhost[:/]")
                if name in WEB_PACKS:  # a web part: browser names only, with the bundler's prefix
                    prefix = {
                        "nextjs": "NEXT_PUBLIC_",
                        "react-vite": "VITE_",
                        "vue-vite": "VITE_",
                        "sveltekit": "PUBLIC_",
                        "nuxt": "NUXT_PUBLIC_",
                    }[name]
                    answers = text.partition(ANSWERS_MARK)[2]
                    self.assertNotIn("API_URL=", text)  # the browser calls its own origin (ADR 0034, #106)
                    self.assertIn(f"{prefix}CLERK_PUBLISHABLE_KEY=\n", answers)
                    self.assertIn(f"{prefix}STRIPE_PUBLISHABLE_KEY=\n", answers)
                    self.assertNotIn("CLERK_SECRET_KEY", text)
                    self.assertNotIn("ANTHROPIC_API_KEY", text)
                    self.assertNotIn("DATABASE_URL", text)
                else:  # a backend: server names, no browser prefix
                    self.assertIn("CLERK_SECRET_KEY=\n", text)
                    self.assertIn("STRIPE_SECRET_KEY=\n", text)
                    self.assertIn("ANTHROPIC_API_KEY=\n", text)
                    self.assertIn("LOG_FORMAT=json\n", text)
                    self.assertIn("CORS_ORIGINS=\n", text)  # the web app is on the API's origin through /api (#106)
                    self.assertNotIn("NEXT_PUBLIC_", text)
                    if name.startswith("spring-boot"):  # Spring (Java or Kotlin) reads no DATABASE_URL
                        self.assertIn("SPRING_DATASOURCE_URL=jdbc:postgresql://localhost:5432/slotwise\n", text)
                        self.assertNotIn("DATABASE_URL=", text.replace("SPRING_DATASOURCE_URL=", ""))
                    elif name == "rails":  # the starter's production-only DATABASE_URL stays the one line
                        self.assertEqual(names.count("DATABASE_URL"), 1)
                        self.assertNotIn("SESSION_SECRET", text)  # Rails has SECRET_KEY_BASE
                    else:
                        self.assertIn("DATABASE_URL=postgres://slotwise:slotwise@localhost:5432/slotwise\n", text)

    def test_env_vars_conditions_name_real_options(self):
        """data/env-vars.yaml: every clause names a question and the start of one of its options, or a pack id."""
        import env_example
        from conditions import parse

        questions = yaml.safe_load((ROOT / "data" / "questionnaire.yaml").read_text())
        options = {q["id"]: [o.lower() for o in q.get("options", [])] for s in questions["sections"] for q in s["questions"]}
        for g in env_example.load_groups():
            for group in parse(g["when"]):
                for qid, op, value in group:
                    with self.subTest(when=g["when"], clause=qid):
                        if qid == "pack.id":
                            self.assertIn(value, self.packs())
                        elif op == "includes":
                            self.assertTrue(any(value.lower() in o for o in options[qid]))
                        elif op != "set":
                            self.assertTrue(any(o.startswith(value.lower()) for o in options[qid]))

    def test_env_example_answers_block_is_absent_when_nothing_applies(self):
        """A web part whose answers name no browser service gets no answers block: it calls the API on its own origin."""
        pack = self.packs()["react-vite"]
        # Sentry in L1 (mobile crashes) or F8 (monitoring) also puts its DSN in the browser: name none
        answers = {"D7": "The framework's own auth (sessions or JWT)", "L2": "None", "L4": "None", "L1": "None", "F8": "Datadog"}
        text = self.plan(pack, **answers)[".env.example"]
        answers = text.partition(ANSWERS_MARK)[2]
        self.assertEqual(
            [line for line in answers.splitlines() if line and not line.startswith("#")],
            [],
        )

    BACKEND_PACKS = (
        "aspnet-core", "django", "fastapi", "fastify", "go", "laravel", "nestjs", "nextjs", "rails", "rust", "spring-boot",
        "spring-boot-kotlin",
    )  # fmt: skip
    BUILT = {  # the D4 and D8 answers a starter builds
        "D4": {"django": "Django ORM", "fastapi": "SQLAlchemy", "aspnet-core": "EF Core", "laravel": "Eloquent",
               "rails": "Active Record", "rust": "SQLx / SeaORM"},
        "D8": {"django": "Celery + Beat", "fastapi": "Celery + Beat", "aspnet-core": "Hangfire (.NET)",
               "laravel": "Laravel queues"},
    }  # fmt: skip

    def test_backend_conventions_name_each_choice_not_built(self):
        """#149, #154, #141, ADR 0047: a chosen ORM, sign-in, job queue or contract test the starter does not build is
        named under "Not built yet" in docs/stack-conventions.md, never left out without a word."""
        packs_ = self.packs()
        for name in self.BACKEND_PACKS:
            extra = {"D2": "Next.js (full-stack)"} if name == "nextjs" else {}
            with self.subTest(pack=name):
                files = self.plan(packs_[name], D4="Drizzle", D7="Auth0", D8="Temporal", H6="Pact (consumer-driven)", **extra)
                todo = section(files["docs/stack-conventions.md"], "## Not built yet")
                for text in ("(D4: Drizzle)", "(D7: Auth0)", "(D8: Temporal)", "(H6: Pact (consumer-driven))"):
                    self.assertIn(text, todo)
                todo = section(
                    self.plan(packs_[name], H6="OpenAPI schema validation", **extra)["docs/stack-conventions.md"], "## Not built yet"
                )
                self.assertIn("(H6: OpenAPI schema validation)", todo)
                built = {qid: by[name] for qid, by in self.BUILT.items() if name in by}
                if built:
                    todo = section(self.plan(packs_[name], **built, **extra)["docs/stack-conventions.md"], "## Not built yet")
                    for qid in built:
                        self.assertNotIn(f"({qid}: ", todo)
                none = self.plan(packs_[name], D8="None", H6="None", **extra)["docs/stack-conventions.md"]
                self.assertNotIn("(D8: ", none)
                self.assertNotIn("(H6: ", none)
        web = self.plan(packs_["nextjs"], D4="Drizzle")["docs/stack-conventions.md"]  # the web app of another backend
        self.assertNotIn("(D4: ", web)

    def test_web_security_headers_follow_g7(self):
        """#158: the web image sends HSTS beside the other headers, and the Content-Security-Policy that G7 asks for,
        which depends on the app, is named under "Not built yet" (with every header, for the server-rendered packs)."""
        packs_ = self.packs()
        headers = ["Rate limiting", "CORS allowlist", "Security headers (CSP, HSTS...)"]
        for name in WEB_PACKS:
            with self.subTest(pack=name):
                files = self.plan(packs_[name], G7=headers)
                todo = section(files["docs/stack-conventions.md"], "## Not built yet")
                self.assertIn("(G7: Security headers (CSP, HSTS...))", todo)
                self.assertIn("Content-Security-Policy", todo)
                if "nginx.conf" in files:
                    self.assertIn('add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;', files["nginx.conf"])
                    self.assertNotIn("Strict-Transport-Security", todo)
                else:  # served by its own Node server, which sends no security header yet
                    self.assertIn("Strict-Transport-Security", todo)
                other = self.plan(packs_[name], G7=["Rate limiting"])["docs/stack-conventions.md"]
                self.assertNotIn("(G7: ", other)

    def test_seed_command_follows_f16(self):
        """#55, F16, ADR 0018: `make seed` runs each stack's seed, a stub until the app has models."""
        stubs = {
            "fastapi": "scripts/seed.py",
            "django": "scripts/seed.py",
            "go": "cmd/seed/main.go",
            "rust": "src/bin/seed.rs",
            "nestjs": "src/seed.ts",
            "nextjs": None,  # a web part more often than a full-stack app: the README says what to add
            "rails": None,  # `rails new` writes db/seeds.rb
            "spring-boot": None,  # its `seed` profile runs Seeder on db/seed.sql (SeederTest covers it)
            "react-vite": None,  # a web app with no database
            "vue-vite": None,
            "fastify": "src/seed.ts",
            "sveltekit": None,  # web apps with no database
            "nuxt": None,
            "angular": None,
            "expo": None,  # a mobile app: its data comes from the backend
            "flutter": None,
            "native-mobile": None,
            "shopify-app": None,  # its data is the shop's, through the Admin API; Prisma keeps only sessions
            "laravel": "database/seeders/DatabaseSeeder.php",
            "aspnet-core": "src/Api/Infrastructure/Seed.cs",  # SeedTests.cs runs it, so coverage counts it
            "spring-boot-kotlin": None,  # like spring-boot
        }
        covered = {"aspnet-core"}  # stubs a test runs, so they count toward coverage
        self.assertEqual(set(stubs), set(self.packs()))
        for name, pack in self.packs().items():
            with self.subTest(pack=name):
                files = self.plan(pack)
                seed = packs.command(pack, "seed")
                self.assertEqual(f"\nseed: ## Load the seed data (safe to run twice)\n\t{seed}\n" in files["Makefile"], bool(seed))
                if stubs[name]:
                    self.assertIn("No seed data yet", files[stubs[name]])
                    if name not in covered:  # never counted at 0%
                        excluded = pack["coverage"].get("exclude", [])
                        self.assertTrue(any(fnmatch.fnmatch(stubs[name], glob) for glob in excluded), excluded)
                todo = section(files["README.md"], "## Not generated yet")
                self.assertIn("`make seed` (F16)" if seed else "seed command for local and staging data (F16)", todo)
                self.assertNotIn("CommandLineRunner", todo)  # the Spring packs ship a seed profile (Seeder), so no TODO for one
                if seed:  # #159: the README names the pack's own seed file, never a Python path in a Rust repo
                    self.assertIn(f"`{pack['seed_file']}`", todo)
                    self.assertNotIn("scripts/seed.py", todo.replace(f"`{pack['seed_file']}`", ""))
                other = self.plan(pack, F16="Copy production into staging")
                self.assertNotIn("\nseed:", other["Makefile"])
                if stubs[name]:
                    self.assertNotIn(stubs[name], other)

    def test_tool_versions_follow_the_pack_toolchain(self):
        """#55, I11: mise reads prefixes, so every stack gets a file; asdf reads only exact versions."""
        for name, pack in self.packs().items():
            floor = pack["toolchain"]["floor"][0]
            exact = {
                "node-pnpm": f"nodejs {floor}\npnpm {pack['toolchain'].get('pnpm')}\n",
                "go": f"golang {floor}\n",
                "rust-cargo": f"rust {floor}\n",
                "flutter": f"flutter {floor}-stable\n",  # the asdf-flutter and mise names of a release
            }
            prefix = {
                "python-uv": f"python {floor}\n",
                "ruby-bundler": f"ruby {floor}\n",
                "java-maven": f"java temurin-{floor}\n",
                "dotnet": f"dotnet {floor}\n",
            }
            toolchain = pack["toolchain"]["name"]
            with self.subTest(pack=name, I11="mise"):
                # native-mobile: no version manager installs the Android SDK, Xcode or Swift (data/repo-tools.yaml)
                self.assertEqual(self.plan(pack).get(".tool-versions"), exact.get(toolchain) or prefix.get(toolchain))
                self.assertNotIn(".tool-versions` (I11)", self.plan(pack)["README.md"])
            with self.subTest(pack=name, I11="asdf"):
                files = self.plan(pack, I11="asdf")
                self.assertEqual(files.get(".tool-versions"), exact.get(toolchain))
                self.assertEqual(".tool-versions` (I11) is not generated: asdf" in files["README.md"], toolchain in prefix)
            with self.subTest(pack=name, I11="None"):
                self.assertNotIn(".tool-versions", self.plan(pack, I11="None"))

    def test_g3_picks_the_security_steps(self):
        g3 = yaml.safe_load((ROOT / "data" / "questionnaire.yaml").read_text())
        options = next(q["options"] for s in g3["sections"] for q in s["questions"] if q["id"] == "G3")
        want = {
            options[0]: ["Dependency scan"],
            options[1]: ["Dependency scan", "SAST"],
            options[2]: ["Dependency scan", "SAST", "Secret scan (the script Lefthook runs)"],
            options[3]: ["Dependency scan", "SAST", "Secret scan (the script Lefthook runs)"],
        }
        for name in ("fastapi", "go"):
            pack = self.packs()[name]
            for option, names in want.items():
                files = self.plan(pack, G3=option)
                steps = yaml.safe_load(files[".github/workflows/ci.yml"])["jobs"]["security"]["steps"]
                got = [s["name"] for s in steps if s.get("name") in ("Dependency scan", "SAST", "Secret scan (the script Lefthook runs)")]
                with self.subTest(pack=name, G3=option):
                    self.assertEqual(got, names)
                    self.assertEqual("Go vulnerability check" in [s.get("name") for s in steps], name == "go")
                    self.assertEqual("TODO: DAST on staging" in files["README.md"], option == options[3])

    def test_smoke_runs_the_scanner_versions_the_security_job_pins(self):
        sys.path.insert(0, str(ROOT / "tests" / "stackpacks"))
        import smoke

        ci = (ROOT / "templates/common/.github/workflows/ci.yml.tmpl").read_text()
        audit = (ROOT / "templates/common/.github/workflows/dependency-audit.yml.tmpl").read_text()
        release = (ROOT / "templates/common/.github/workflows/release.yml.tmpl").read_text()
        workflow = (ROOT / ".github/workflows/stack-packs.yml").read_text()
        self.assertIn("uvx semgrep==1.190.0 scan --config p/default --error --metrics off", ci)
        self.assertIn(f"go run {smoke.GOVULNCHECK} ./...", ci)
        self.assertIn(f"go install {smoke.GOVULNCHECK}", audit)  # ADR 0029: the audit runs CI's scanners
        # the Security scan and the Licence check (ci.yml), the audit, the SBOM (release.yml) and the smoke: one pin
        every = ci + audit + release + workflow
        osv = re.findall(r"osv-scanner/releases/download/(v[\d.]+)/osv-scanner_linux_amd64", every)
        sums = re.findall(r'echo "([0-9a-f]{64})  \$RUNNER_TEMP/osv-scanner"', every)
        self.assertEqual((len(osv), len(set(osv)), len(sums), len(set(sums))), (5, 1, 5, 1))

    def test_licence_check_and_sbom(self):
        """ADR 0030, G6: the Licence check job blocks or reports GPL / AGPL; nothing for "None"."""
        options = next(q for q in load_questions(ROOT / "data" / "questionnaire.yaml") if q["id"] == "G6")["options"]
        pack = self.packs()["fastapi"]
        for option, block in ((options[0], "yes"), (options[1], "no"), (options[2], None)):
            with self.subTest(G6=option):
                jobs = yaml.safe_load(self.plan(pack, G6=option)[".github/workflows/ci.yml"])["jobs"]
                if block is None:
                    self.assertNotIn("licences", jobs)
                    continue
                step = next(s for s in jobs["licences"]["steps"] if s.get("name") == "Licence check")
                self.assertEqual(step["env"]["BLOCK"], block)
                self.assertIn("--licenses", step["run"])
        release = (ROOT / "templates/common/.github/workflows/release.yml.tmpl").read_text()
        self.assertIn("--all-packages", release)  # without it the SBOM holds only vulnerable packages

    def test_bundle_size_and_performance_budgets(self):
        """ADR 0030, H10: a web pack names its bundle folder; CI measures it; k6 or Lighthouse run after staging."""
        packs = self.packs()
        web = [p for p in (*WEB_PACKS, "shopify-app") if p in packs]
        self.assertEqual([p for p in web if "bundle" not in packs[p]], [])
        self.assertEqual([p for p in packs if "bundle" in packs[p] and p not in web], [])
        options = next(q for q in load_questions(ROOT / "data" / "questionnaire.yaml") if q["id"] == "H10")["options"]
        for name in ("react-vite", "fastapi"):
            for option in options:
                with self.subTest(pack=name, H10=option):
                    files = self.plan(packs[name], H10=option)
                    jobs = yaml.safe_load(files[".github/workflows/ci.yml"])["jobs"]
                    self.assertEqual("bundle-size" in jobs, name == "react-vite" and option == options[0])
        templates = ROOT / "templates/common"
        deploy = (templates / ".github/workflows/deploy-main.yml.tmpl").read_text()
        self.assertEqual(deploy.count("k6/releases/download/v2.4.0/k6-v2.4.0-linux-amd64.tar.gz"), 1)
        self.assertIn("5a5ecf23529ccf93135bc7e5b0c1cd5126ecf5f2672e22eed1556a0ab74abb87  $RUNNER_TEMP/k6.tar.gz", deploy)
        self.assertIn('"p(95)<500"', (templates / "perf/api-p95.js.tmpl").read_text())
        self.assertIn('"minScore": 0.9', (templates / "lighthouserc.json.tmpl").read_text())

    def test_dependency_audit(self):
        """ADR 0029 (#87): every pack repo on GitHub Actions gets the monthly audit, whatever N2 says."""
        for name in ("fastapi", "go", "flutter"):
            pack = self.packs()[name]
            files = self.plan(pack, N2=["Lint + format"])
            with self.subTest(pack=name):
                flow = yaml.safe_load(files[".github/workflows/dependency-audit.yml"])
                self.assertEqual(flow["permissions"], {"contents": "read"})
                self.assertEqual(flow["jobs"]["audit"]["permissions"], {"contents": "read", "issues": "write"})
                self.assertEqual(set(flow[True]), {"schedule", "workflow_dispatch"})  # YAML reads `on` as True
                text = files[".github/workflows/dependency-audit.yml"]
                self.assertNotIn("--allow-no-lockfiles", text)  # 128 (no packages) must not read as clean
                self.assertIn("128)", text)
                self.assertEqual("Go vulnerability check" in text, name == "go")
                self.assertIn("## Dependency audit", files["README.md"])
            with self.subTest(pack=name, N1="GitLab CI"):
                files = self.plan(pack, N1="GitLab CI")
                self.assertNotIn(".github/workflows/dependency-audit.yml", files)
                self.assertIn("a monthly dependency audit that files an issue", files["README.md"])

    def test_every_base_image_is_pinned_by_digest(self):
        """ADR 0011: each FROM is tag@index digest, or a stage named earlier in the same file."""
        pinned = re.compile(r"^FROM\s+([^\s@]+:[^\s@]+)@sha256:[0-9a-f]{64}(\s+AS\s+(\S+))?\s*$", re.I)
        stage = re.compile(r"^FROM\s+(\S+)(\s+AS\s+(\S+))?\s*$", re.I)
        copy_from = re.compile(r"^COPY\s+--from=(\S+)", re.I)
        for name in self.packs():
            if name in MOBILE_PACKS:
                continue
            text = (ROOT / "stack-packs" / name / "files/Dockerfile.tmpl").read_text()
            stages = set()  # Docker compares stage names without case
            for line in text.splitlines():
                with self.subTest(pack=name, line=line):
                    if line.upper().startswith("FROM "):
                        m = pinned.match(line) or stage.match(line)
                        self.assertTrue(pinned.match(line) or (m and m.group(1).lower() in stages), "not pinned")
                        self.assertNotIn("{{", line)
                        if m.group(3):
                            stages.add(m.group(3).lower())
                    elif (c := copy_from.match(line)) and c.group(1).lower() not in stages:
                        self.assertRegex(c.group(1), r"^[^\s@]+:[^\s@]+@sha256:[0-9a-f]{64}$", "an image, not pinned")

    def test_base_image_tags_match_the_pack_toolchain(self):
        tags = {"rails": "ruby:{}-slim", "spring-boot": "eclipse-temurin:{}-j", "go": "golang:{}-alpine", "rust": "rust:{}-slim"}
        for name, tag in tags.items():
            with self.subTest(pack=name):
                text = (ROOT / "stack-packs" / name / "files/Dockerfile.tmpl").read_text()
                self.assertIn("FROM " + tag.format(self.packs()[name]["toolchain"]["floor"][0]), text)

    def test_bots_keep_the_base_image_digests_current(self):
        renovate = json.loads(self.plan(self.packs()["fastapi"])["renovate.json"])
        rule = next(r for r in renovate["packageRules"] if r.get("matchUpdateTypes") == ["digest"])
        self.assertEqual((rule["matchDatasources"], rule["automerge"], rule["minimumReleaseAge"]), (["docker"], True, None))
        self.assertEqual(rule["matchManagers"], ["dockerfile"])
        # the automerge covers only the images the packs ship
        shipped = set()
        for name in self.packs():
            if name in MOBILE_PACKS:
                continue
            text = (ROOT / "stack-packs" / name / "files/Dockerfile.tmpl").read_text()
            shipped |= set(re.findall(r"^(?:FROM\s+|COPY\s+--from=)([^\s:@]+):", text, re.M))
        names = rule["matchPackageNames"]
        covered = {i for i in shipped if i in names or (i.startswith("gcr.io/distroless/") and "gcr.io/distroless/**" in names)}
        self.assertEqual(covered, shipped)
        for name in ("fastapi", "nextjs"):
            with self.subTest(pack=name):
                dependabot = yaml.safe_load(self.plan(self.packs()[name], I12="Dependabot")[".github/dependabot.yml"])
                docker = [u for u in dependabot["updates"] if u["package-ecosystem"] == "docker"]
                self.assertEqual(docker[0]["directories"], ["/"])
                readmes = {i12: self.plan(self.packs()[name], I12=i12)["README.md"] for i12 in ("Renovate", "Dependabot", "Manual")}
                self.assertIn("## Base images", readmes["Manual"])
                self.assertIn("bump them by hand", readmes["Manual"])
                self.assertIn('"docker base image digests"', readmes["Renovate"])
                self.assertIn("may not raise one for a new build of the same tag", readmes["Dependabot"])
        no_docker = self.plan(self.packs()["fastapi"], I12="Dependabot", F11="No Docker")
        self.assertNotIn("docker", no_docker[".github/dependabot.yml"])
        self.assertNotIn("## Base images", no_docker["README.md"])

    def test_apps_repo_dependabot_watches_each_app_dockerfile(self):
        data = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        data["answers"]["I12"]["value"] = "Dependabot"
        for qid, value in (("C1", "Yes"), ("D2", "FastAPI"), ("C2", "Next.js (React)")):
            data["answers"][qid]["value"] = value
        repo = {"name": "slotwise", "kind": "apps", "stack": "FastAPI + Next.js (React)", "path": "slotwise"}
        files, _ = generate.plan_repo(repo, data, ROOT / "templates", "", packs=self.packs())
        dependabot = yaml.safe_load(files[".github/dependabot.yml"][0])
        docker = [u for u in dependabot["updates"] if u["package-ecosystem"] == "docker"]
        self.assertEqual(docker[0]["directories"], ["/apps/*"])
        # the glob must reach every Dockerfile the repo gets
        self.assertEqual(sorted(p for p in files if p.endswith("Dockerfile")), ["apps/backend/Dockerfile", "apps/web/Dockerfile"])
        self.assertIn("The Dockerfiles pin each base image", files["README.md"][0])

    def test_sast_leaves_out_only_the_rails_dev_and_test_configs(self):
        sys.path.insert(0, str(ROOT / "tests" / "stackpacks"))
        import smoke

        excludes = ["--exclude", "config/environments/development.rb", "--exclude", "config/environments/test.rb"]
        base = ["uvx", "semgrep==1.190.0", "scan", "--config", "p/default", "--error", "--metrics", "off"]
        for name, pack in self.packs().items():
            with self.subTest(pack=name), tempfile.TemporaryDirectory() as tmp:
                ci = Path(tmp) / ".github/workflows/ci.yml"
                ci.parent.mkdir(parents=True)
                ci.write_text(self.plan(pack)[".github/workflows/ci.yml"])
                self.assertEqual(smoke.sast_command(Path(tmp)), base + (excludes if name == "rails" else []))

    def test_web_packs_ship_a_playwright_smoke_that_vitest_skips(self):
        for name in ("nextjs", "react-vite"):
            files = self.plan(self.packs()[name])
            with self.subTest(pack=name):
                q = '"' if name == "nextjs" else "'"  # each pack keeps its generator's quote style
                self.assertIn(f"testDir: {q}./e2e{q}", files["playwright.config.ts"])
                self.assertIn(f"getByRole({q}heading{q}, {{ level: 1 }})", files["e2e/smoke.spec.ts"])
                vitest = "vitest.config.mts" if name == "nextjs" else "vitest.config.ts"
                self.assertIn(f"{q}e2e/**{q}", files[vitest])
                self.assertIn("/test-results/", files[".gitignore"].splitlines())
                self.assertIn("@playwright/test@1.66.1", [a for argv in self.packs()[name]["create"]["after"] for a in argv])

    def test_fastapi_commands_rendered(self):
        self.run_gen()
        api = self.ws / "slotwise-api"
        commands = (api / ".claude/hooks/commands.sh").read_text()
        self.assertIn('TEST_CMD="uv run pytest"\n', commands)
        self.assertNotIn("TODO", commands)
        ci = yaml.safe_load((api / WORKFLOWS / "ci.yml").read_text())
        for job in ("lint", "typecheck", "unit-tests"):
            with self.subTest(job=job):
                steps = ci["jobs"][job]["steps"]
                self.assertFalse([s for s in steps if "MESSAGE" in s.get("env", {})], "no placeholder step")
                self.assertTrue(any(s.get("uses", "").startswith("astral-sh/setup-uv@") for s in steps))
        allow = json.loads((api / SETTINGS).read_text())["permissions"]["allow"]
        self.assertEqual(allow, ["Bash(make test)", "Bash(make lint)"])

    def test_no_allowlist_without_the_standard_option(self):
        for option in (J1_OPTIONS[0], J1_OPTIONS[2]):
            with self.subTest(option):
                settings = json.loads(self.plan(self.packs()["fastapi"], J1=option)[SETTINGS])
                self.assertEqual(settings["permissions"]["allow"], [])

    def test_allowlisted_make_targets_ask_before_their_definitions_change(self):
        base = ["Bash(git push *)", "Edit(./.claude/hooks/**)", "Edit(./.claude/settings*.json)"]
        make = ["GNUmakefile", "makefile", "Makefile"]
        oxlint = [".oxlintrc.*", "oxlint.config.*", "**/.oxlintrc.*", "**/oxlint.config.*"]
        node = ["package.json", "**/package.json", ".npmrc", "pnpm-workspace.yaml", ".pnpmfile.*", ".prettierrc*", "prettier.config.*"]
        js = ["eslint.config.*", "vite.config.*", "vitest.config.*", "vitest.workspace.*"]
        nested_prettier = ["**/.prettierrc*", "**/prettier.config.*"]
        own = {
            "fastapi": [
                "pyproject.toml",
                "**/conftest.py",
                "setup.cfg",
                "tox.ini",
                "pytest.ini",
                "pytest.toml",
                ".pytest.ini",
                "ruff.toml",
                ".ruff.toml",
                "uv.toml",
                "mypy.ini",
                ".mypy.ini",
            ],
            # their format runs Prettier, which reads the nearest config: nested ones are guarded too
            "nestjs": node + nested_prettier + js + oxlint,
            "nextjs": node + nested_prettier + js,
            "react-vite": node + nested_prettier + js + oxlint,
            "vue-vite": node + nested_prettier + js + oxlint,
            "fastify": node + nested_prettier + js + oxlint,
            "sveltekit": node + nested_prettier + js + oxlint + ["svelte.config.*"],
            "nuxt": node + nested_prettier + js + oxlint + ["nuxt.config.*"],
            "angular": node + nested_prettier + js + oxlint + ["angular.json"],
            "rails": [
                "Gemfile",
                "Rakefile",
                ".rubocop",
                ".rubocop.yml",
                "**/.rubocop.yml",
                ".config/.rubocop.yml",
                ".config/rubocop/config.yml",
                ".bundle/**",
                "bin/**",
            ],
            "spring-boot": ["pom.xml", "mvnw", "mvnw.cmd", ".mvn/**"],
            "aspnet-core": [
                "global.json",
                "Directory.Build.props",
                "Directory.Packages.props",
                "**/*.csproj",
                "*.slnx",
                "**/.editorconfig",
                "**/packages.lock.json",
                "nuget.config",
            ],
            "laravel": [
                "composer.json",
                "composer.lock",
                "phpstan.neon",
                "phpstan.neon.dist",
                "pint.json",
                "phpunit.xml",
                "phpunit.xml.dist",
            ],
        }
        own["spring-boot-kotlin"] = own["spring-boot"]  # the same Maven build (`pack.id = spring-boot` matches it)
        own["django"] = own["fastapi"]
        own["go"] = ["go.mod", "go.work", ".golangci.yml", ".golangci.yaml", ".golangci.toml", ".golangci.json"]
        own["go"] += ["**/go.mod", "**/.golangci.*"]  # go and golangci-lint read the nearest one
        rust = ["Cargo.toml", "rustfmt.toml", ".rustfmt.toml", "clippy.toml", ".clippy.toml"]
        rust += [".cargo/config.toml", ".cargo/config", ".cargo/**", "rust-toolchain.toml", "rust-toolchain"]
        own["rust"] = rust + ["build.rs", "**/build.rs", "**/Cargo.toml"]  # cargo runs build scripts when the hooks lint and test
        prettier = [".prettierrc*", "prettier.config.*", "**/.prettierrc*", "**/prettier.config.*"]
        own["expo"] = node[:5] + prettier + ["eslint.config.*", "jest.config.*", "babel.config.*", "tsconfig.json"]
        own["flutter"] = ["pubspec.yaml", "analysis_options.yaml", "**/pubspec.yaml", "**/analysis_options.yaml"]
        own["native-mobile"] = ["scripts/native.sh", "android/gradlew", "android/gradle.properties", "android/gradle/**"]
        own["native-mobile"] += ["**/*.gradle.kts", "ios/AppCore/Package.swift", "ios/project.yml"]  # Gradle and SwiftPM run them
        own["shopify-app"] = (
            node + prettier[2:] + ["eslint.config.*", ".eslintrc*"] + js[1:] + ["shopify.web.toml"]
        )  # `shopify app dev` runs its commands
        for name, pack in self.packs().items():
            for option in J1_OPTIONS:
                with self.subTest(pack=name, J1=option):
                    perms = json.loads(self.plan(pack, J1=option)[SETTINGS])["permissions"]
                    # hooks run the pack's commands outside the sandbox, so Auto asks too; Conservative asks for every edit anyway
                    guarded = [f"Edit(./{f})" for f in make + own[name] + ["lefthook.yml"]] if option != J1_OPTIONS[0] else []
                    escape = ["Bash(dangerouslyDisableSandbox:true)"] if option == J1_OPTIONS[2] else []
                    self.assertEqual(bool(perms["allow"]), option == J1_OPTIONS[1])
                    gate = [
                        "Edit(./.buildstrata/coverage.json)",
                        "Edit(./scripts/check-coverage.py)",
                    ]  # the test profile asks for a coverage target; the tool's own config is guarded too
                    rc = ["Edit(./.coveragerc)", "Edit(./.coveragerc.toml)"]
                    gate += {"fastapi": rc, "django": rc, "rails": ["Edit(./.simplecov)"]}.get(name, [])
                    self.assertEqual(perms["ask"], base[:1] + escape + gate + base[1:] + guarded)

    def test_auto_mode_sandbox_denies_writes_to_every_guarded_file(self):
        for name, pack in self.packs().items():
            settings = json.loads(self.plan(pack, J1=J1_OPTIONS[2])[SETTINGS])
            deny = settings["sandbox"]["filesystem"]["denyWrite"]
            with self.subTest(pack=name):
                self.assertIn("./.claude/hooks", deny)
                for rule in settings["permissions"]["ask"]:
                    if not rule.startswith("Edit("):
                        continue
                    path = rule[len("Edit(") : -1].removesuffix("/**")
                    self.assertTrue(any(fnmatch.fnmatchcase(d, path) for d in deny), f"{rule} has no denyWrite entry")
                for entry in deny:  # Linux ignores a wildcard inside a write path, so names are spelled out
                    self.assertNotIn("*", entry.replace("/**/", "/"), entry)

    def test_auto_mode_sandbox_spells_out_every_oxlint_config_name(self):
        names = (".oxlintrc.json", ".oxlintrc.jsonc", "oxlint.config.ts", "oxlint.config.mts")
        for name in ("nestjs", "react-vite"):
            deny = json.loads(self.plan(self.packs()[name], J1=J1_OPTIONS[2])[SETTINGS])["sandbox"]["filesystem"]["denyWrite"]
            for config in names:
                with self.subTest(pack=name, config=config):
                    self.assertIn(f"./{config}", deny)
                    self.assertIn(f"./**/{config}", deny)

    def test_nestjs_guards_and_pins_every_prettier_config(self):
        names = (".prettierrc", ".prettierrc.json", ".prettierrc.yaml", ".prettierrc.mjs", "prettier.config.js", "prettier.config.ts")
        pack = self.packs()["nestjs"]
        settings = json.loads(self.plan(pack, J1=J1_OPTIONS[2])[SETTINGS])
        deny = settings["sandbox"]["filesystem"]["denyWrite"]
        for config in names:
            with self.subTest(config=config):
                self.assertIn(f"./{config}", deny)
                self.assertIn(f"./**/{config}", deny)
        self.assertLessEqual({"Edit(./**/.prettierrc*)", "Edit(./**/prettier.config.*)"}, set(settings["permissions"]["ask"]))
        self.assertEqual(pack["commands"]["format"][-3:], ["--config", ".prettierrc", "--no-editorconfig"])

    def test_every_node_formatter_guards_nested_prettier_configs(self):
        # Prettier reads the nearest config, and a JS one runs code when the hooks format outside the sandbox.
        node_formatters = {n for n, p in self.packs().items() if p["commands"].get("format", [""])[0] in ("pnpm", "npx", "npm")}
        self.assertEqual(
            node_formatters,
            {"nestjs", "nextjs", "react-vite", "vue-vite", "fastify", "sveltekit", "nuxt", "angular", "expo", "shopify-app"},
        )
        for name in sorted(node_formatters):
            settings = json.loads(self.plan(self.packs()[name], J1=J1_OPTIONS[2])[SETTINGS])
            with self.subTest(pack=name):
                self.assertIn("Edit(./**/prettier.config.*)", settings["permissions"]["ask"])
                self.assertIn("./**/prettier.config.js", settings["sandbox"]["filesystem"]["denyWrite"])

    def test_auto_mode_sandbox_spells_out_every_nested_go_guard(self):
        deny = json.loads(self.plan(self.packs()["go"], J1=J1_OPTIONS[2])[SETTINGS])["sandbox"]["filesystem"]["denyWrite"]
        for config in ("go.mod", ".golangci.yml", ".golangci.yaml", ".golangci.toml", ".golangci.json"):
            with self.subTest(config):
                self.assertIn(f"./**/{config}", deny)

    def test_rails_keeps_every_credentials_key_out_of_the_image_and_git(self):
        files = self.plan(self.packs()["rails"])
        # Docker's `*` stops at `/`: config/credentials/production.key needs `**`
        self.assertIn("config/**/*.key", files[".dockerignore"].splitlines())
        self.assertLessEqual({"/config/*.key", "/config/credentials/*.key"}, set(files[".gitignore"].splitlines()))

    def test_django_settings_pick_their_module_and_only_development_reads_env(self):
        pack = self.packs()["django"]
        files = self.plan(pack)
        self.assertIn("DJANGO_SETTINGS_MODULE = config.settings.test\n", files["pytest.ini"])
        self.assertIn("django_settings_module = config.settings.test\n", files["mypy.ini"])
        for name in ("dev", "migrate", "migration", "shell"):  # manage.py alone names config.settings, which refuses
            self.assertIn("--settings=config.settings.local", pack["commands"][name], name)
        self.assertIn("raise ImproperlyConfigured(", files["config/settings/__init__.py"])
        self.assertIn("read_env", files["config/settings/local.py"])
        for rel in ("config/settings/base.py", "config/settings/test.py", "config/settings/production.py"):
            self.assertNotIn("read_env", files[rel], rel)  # tests and servers never read .env
        self.assertIn('SECRET_KEY = env("DJANGO_SECRET_KEY")\n', files["config/settings/production.py"])
        for rel in ("config/wsgi.py", "config/asgi.py", "config/celery.py"):
            self.assertIn('os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")', files[rel])
        self.assertIn("config/settings/**", pack["coverage"]["exclude"])

    def test_django_admin_follows_d18(self):
        """ADR 0036: no admin site unless D18 = Yes."""
        pack = self.packs()["django"]
        env_name = "." + "env.example"  # built, so no line names an env file
        off = self.plan(pack, D18="No")
        self.assertNotIn("admin", off["config/urls.py"])
        self.assertNotIn('"django.contrib.admin"', off["config/settings/base.py"])
        for rel in (
            "apps/accounts/admin.py",
            "apps/accounts/management/commands/create_dev_admin.py",
            "apps/accounts/tests/test_create_dev_admin.py",
        ):
            self.assertNotIn(rel, off)
        self.assertNotIn("DEV_ADMIN", off[env_name])
        self.assertNotIn("create_dev_admin", off["docs/stack-conventions.md"])
        on = self.plan(pack, D18="Yes")
        self.assertIn('path("admin/", admin.site.urls)', on["config/urls.py"])
        self.assertIn('"django.contrib.admin"', on["config/settings/base.py"])
        for rel in (
            "apps/accounts/admin.py",
            "apps/accounts/management/commands/create_dev_admin.py",
            "apps/accounts/tests/test_create_dev_admin.py",
        ):
            self.assertIn(rel, on)
        self.assertIn("DEV_ADMIN_EMAIL=", on[env_name])

    def test_expo_min_sdk_follows_e9(self):
        """ADR 0038: E9's Android minimum is set with expo-build-properties; "Latest two" keeps the TODO."""
        pack = self.packs()["expo"]

        def extras(e9):
            return " ".join(" ".join(c) for c in packs.extra_commands(pack, {"E9": {"value": e9, "source": "user"}}))

        for e9, sdk in (("iOS 15 / Android 8 (API 26)", 26), ("iOS 16 / Android 10 (API 29)", 29)):
            with self.subTest(e9=e9):
                files = self.plan(pack, E9=e9)
                self.assertIn(f"minSdkVersion: {sdk}", files["app.config.ts"])
                self.assertIn("expo-build-properties@", extras(e9))
                self.assertNotIn("TODO", files["docs/stack-conventions.md"].split("## Not built yet")[0].split("Minimum OS")[-1])
        latest = self.plan(pack, E9="Latest two major versions")
        self.assertNotIn("minSdkVersion", latest["app.config.ts"])
        self.assertNotIn("expo-build-properties", extras("Latest two major versions"))
        self.assertIn("TODO", latest["docs/stack-conventions.md"])

    def test_native_minimum_os_follows_e9(self):
        """#153: the native apps took iOS 17 and API 26 whatever E9 said; "Latest two" keeps a TODO, as Expo does."""
        pack = self.packs()["native-mobile"]
        for e9, ios, sdk in (("iOS 15 / Android 8 (API 26)", 15, 26), ("iOS 16 / Android 10 (API 29)", 16, 29)):
            with self.subTest(e9=e9):
                files = self.plan(pack, E9=e9)
                self.assertIn(f'    iOS: "{ios}.0"\n', files["ios/project.yml"])
                self.assertIn(f"platforms: [.iOS(.v{ios}), .macOS(.v14)]", files["ios/AppCore/Package.swift"])
                self.assertIn(f"        minSdk = {sdk}\n", files["android/app/build.gradle.kts"])
                conventions = files["docs/stack-conventions.md"]
                self.assertIn(f"iOS {ios} ", section(conventions, "## Minimum OS versions", "## "))
                self.assertNotIn("(E9", section(conventions, "## Not built yet"))
        latest = self.plan(pack, E9="Latest two major versions")["docs/stack-conventions.md"]
        self.assertIn("(E9: Latest two major versions)", section(latest, "## Not built yet"))

    def test_native_android_ships_its_lock_files(self):
        """#156: OSV-Scanner reads gradle.lockfile, not libs.versions.toml; the app had none, so nothing was scanned."""
        files = self.plan(self.packs()["native-mobile"])
        lock = files["android/app/gradle.lockfile"]
        self.assertIn("org.jetbrains.kotlinx:kotlinx-serialization-json:", lock)
        self.assertIn("releaseRuntimeClasspath", lock)
        self.assertIn("com.android.application:", files["android/buildscript-gradle.lockfile"])
        self.assertIn("lockAllConfigurations()", files["android/app/build.gradle.kts"])
        self.assertIn("activateDependencyLocking()", files["android/build.gradle.kts"])
        self.assertIn("lock) gradle buildEnvironment :app:dependencies --write-locks", files["scripts/native.sh"])
        self.assertIn("sh scripts/native.sh lock", files["docs/stack-conventions.md"])

    def test_native_android_lock_files_match_the_catalog(self):
        """The lock files hold the catalog's exact versions. A generated project's own build keeps them in step:
        Gradle's default lock mode fails any build whose libraries differ from the lock state, so it is never relaxed."""
        import tomllib

        files = self.plan(self.packs()["native-mobile"])
        catalog = tomllib.loads(files["android/gradle/libs.versions.toml"])
        lock = files["android/app/gradle.lockfile"]
        for name, lib in catalog["libraries"].items():
            if "version" in lib:
                with self.subTest(library=name):
                    self.assertIn(f"{lib['module']}:{catalog['versions'][lib['version']['ref']]}=", lock)
        agp = catalog["versions"]["agp"]
        self.assertIn(f"com.android.application:com.android.application.gradle.plugin:{agp}=", files["android/buildscript-gradle.lockfile"])
        for rel in ("android/app/build.gradle.kts", "android/build.gradle.kts", "android/settings.gradle.kts"):
            self.assertNotIn("LENIENT", files.get(rel, ""), rel)

    def test_nuxt_spa_follows_c6(self):
        """ADR 0041: C6 = SPA turns server rendering off; the Nitro server (API proxy, health route) stays."""
        pack = self.packs()["nuxt"]
        self.assertIn("ssr: false", self.plan(pack, C6="SPA")["nuxt.config.ts"])
        for c6 in ("SSR", "Hybrid"):
            with self.subTest(c6=c6):
                self.assertNotIn("ssr: false", self.plan(pack, C6=c6)["nuxt.config.ts"])

    def test_django_production_needs_an_smtp_host_only_with_an_email_service(self):
        """#103: with D12 = None the production image stopped at startup for want of SMTP_HOST."""
        pack = self.packs()["django"]
        with_email = self.plan(pack)["config/settings/production.py"]
        self.assertIn('MAILERS = {"default": smtp_mailer(tls=True)}', with_email)
        none = self.plan(pack, D12="None")
        self.assertNotIn("smtp_mailer", none["config/settings/production.py"])
        self.assertNotIn("SMTP_HOST", none["Dockerfile"])

    def test_django_optional_parts_follow_the_answers(self):
        pack = self.packs()["django"]
        full = self.plan(pack)  # the test profile: D5 Redis / Valkey, D8 Celery + Beat, D10 S3
        self.assertIn("django_redis.cache.RedisCache", full["config/settings/base.py"])
        self.assertIn("storages.backends.s3.S3Storage", full["config/settings/base.py"])
        self.assertIn("CELERY_BEAT_SCHEDULE", full["config/settings/base.py"])
        for rel in ("config/celery.py", "config/__init__.py", "apps/common/tasks.py", "apps/common/tests/test_tasks.py"):
            self.assertIn(rel, full)
        bare = self.plan(pack, D5="None", D8="None", D10="None")
        for rel in ("config/celery.py", "config/__init__.py", "apps/common/tasks.py", "apps/common/tests/test_tasks.py"):
            self.assertNotIn(rel, bare)  # config/__init__.py then comes from startproject
        for text in ("django_redis", "storages", "CELERY_"):
            self.assertNotIn(text, bare["config/settings/base.py"])

    def test_rails_tests_that_the_locked_gems_run_on_the_ci_ruby(self):
        pack = self.packs()["rails"]
        files = self.plan(pack)
        floor = pack["toolchain"]["floor"][0]
        self.assertIn(f'Gem::Version.new("{floor}.99")', files["test/gems_ruby_test.rb"])
        self.assertIn(f"CI and the Docker image run Ruby {floor}", files["docs/stack-conventions.md"])

    def test_nginx_listens_on_ipv4_only(self):
        listens = re.findall(r"(?m)^\s*listen .*$", self.plan(self.packs()["react-vite"])["nginx.conf"])
        self.assertEqual([line.strip() for line in listens], ["listen 5173;"])

    def test_spring_initializr_download_is_https_only(self):
        curl = self.packs()["spring-boot"]["create"]["run"][0]
        self.assertEqual(curl[curl.index("--proto") + 1], "=https")
        self.assertIn("--tlsv1.2", curl)
        self.assertIn("-fsSL", curl)

    def test_readme_does_not_claim_the_ask_rules_close_the_gap(self):
        for option in J1_OPTIONS[1:]:
            with self.subTest(option):
                readme = self.plan(self.packs()["fastapi"], J1=option)["README.md"]
                self.assertIn("does not close it", readme)

    def apps_repo(self, **answers):
        """Generate one apps repo and return it."""

        def fn(d):
            d["repos"] = [{"name": "slotwise", "kind": "apps", "stack": "apps", "path": "slotwise"}]
            d["answers"]["N2"]["value"] = list(N2_JOBS) + [E2E_OPTION]
            for qid, value in answers.items():
                if qid == "D2":
                    fit_backend(d["answers"], value)
                else:
                    d["answers"][qid]["value"] = value

        self.edit(fn)
        self.run_gen()
        return self.ws / "slotwise"

    def test_apps_repo_with_packs_points_to_each_app(self):
        repo = self.apps_repo()
        parts = "apps/backend (FastAPI), apps/web (Next.js (React)), apps/mobile (Flutter)"
        for rel in ("README.md", ".claude/skills/project-conventions/SKILL.md", ".claude/hooks/commands.sh"):
            text = (repo / rel).read_text()
            with self.subTest(file=rel):
                self.assertIn(parts, text)
                for false_claim in ("no stack pack", "a stack pack adds", "repo-level commands are not set"):
                    self.assertNotIn(false_claim, text)
        self.assertIn("docs/stack-conventions.md", (repo / "README.md").read_text())
        # #80: the root runs every app, so CI, the hooks and the Makefile run real commands
        commands = (repo / ".claude/hooks/commands.sh").read_text()
        for var, target in (("FORMAT_CMD", "format"), ("LINT_CMD", "lint"), ("TEST_CMD", "test")):
            self.assertIn(f'{var}="make {target}"', commands)
        makefile = (repo / "Makefile").read_text()
        self.assertIn("test: backend-test web-test mobile-test ## Run every app's tests\n", makefile)
        self.assertIn("backend-test:\n\tcd apps/backend && uv run pytest\n", makefile)
        self.assertIn("\t$(MAKE) -j2 --no-print-directory backend-dev web-dev\n", makefile)  # mobile-dev needs a device: alone
        self.assertIn("mobile-dev:\n\tcd apps/mobile && flutter run --dart-define-from-file=.env\n", makefile)
        self.assertNotIn("## Not here yet", (repo / "README.md").read_text())
        self.assertIn(
            "if [ -f apps/backend/pyproject.toml ]; then", (repo / "mise.toml").read_text()
        )  # ./setup skips an app not created yet
        ci = yaml.safe_load((repo / ".github/workflows/ci.yml").read_text())
        runs = {job: [step.get("run", "") for step in v["steps"]] for job, v in ci["jobs"].items()}
        self.assertIn("make test\n", runs["unit-tests"])
        self.assertIn("make lint\n", runs["lint"])
        self.assertIn("uv sync --locked\n", runs["unit-tests"])
        self.assertNotIn("exit 1", "".join(runs["unit-tests"] + runs["lint"] + runs["typecheck"]))
        e2e = (repo / ".github/workflows/e2e.yml").read_text()
        self.assertIn("make e2e", e2e)
        self.assertNotIn("exit 1", e2e)
        settings = json.loads((repo / SETTINGS).read_text())["permissions"]
        self.assertEqual((settings["allow"], len(settings["ask"])), ([], 3))
        for app, command in (("backend", "uv run pytest"), ("web", "pnpm exec vitest run")):
            doc = (repo / "apps" / app / "docs/stack-conventions.md").read_text()
            self.assertIn(f"`{command}`", doc)

    def test_apps_repo_gets_no_folder_for_server_rendered_pages_or_a_pwa(self):
        # Every backend option has a pack now, so an apps repo always has one; its other parts may have none.
        repo = self.apps_repo(
            D2="Express / Fastify",
            C2="Server-rendered by the backend (templates + HTMX / Hotwire)",
            C4="Tailwind only",  # shadcn/ui fits React only (#45)
            E2="PWA only",
            E11="None (store releases only)",
        )
        readme = (repo / "README.md").read_text()
        self.assertNotIn("## Not here yet", readme)  # `stackpack.py notice` says what the backend still lacks (#119)
        self.assertEqual([p.name for p in (repo / "apps").iterdir()], ["backend"])
        self.assertIn(
            "repo-level commands are not set for a repo with several apps (apps/backend (Express / Fastify))",
            (repo / ".github/workflows/ci.yml").read_text(),
        )

    def test_ci_yaml_parses_for_each_pack(self):
        for name, pack in self.packs().items():
            with self.subTest(pack=name):
                ci = yaml.safe_load(self.plan(pack)[".github/workflows/ci.yml"])
                self.assertEqual(ci["permissions"], {"contents": "read"})
                server = "health" in pack  # a mobile app has no Dockerfile, so no image to build
                self.assertEqual(server, any((pack.folder / "files").glob("Dockerfile*")))
                want = set(N2_JOBS.values()) - (set() if server else {"docker-build"})
                self.assertEqual(set(ci["jobs"]) - set(ANSWER_JOBS), want)
                runs = {job: [s.get("run", "").strip() for s in body["steps"]] for job, body in ci["jobs"].items()}
                locked = " --locked" if pack["toolchain"]["name"] == "python-uv" else ""
                for job in ("lint", "unit-tests"):
                    self.assertIn(packs.command(pack, "install") + locked, runs[job])
                self.assertIn(packs.command(pack, "lint"), runs["lint"])
                # the test profile asks for a coverage target, so the unit tests run once, with coverage, then the gate
                self.assertIn(shlex.join(pack["coverage"]["run"]), runs["unit-tests"])
                self.assertIn("python3 -I scripts/check-coverage.py", runs["unit-tests"])
                self.assertEqual(ci["jobs"]["unit-tests"]["name"], "Unit tests and coverage gate")
                # no type check command means the build checks the types (Next.js)
                self.assertIn(packs.command(pack, "typecheck") or packs.command(pack, "build"), runs["typecheck"])
                if server:
                    self.assertIn("docker build .", runs["docker-build"])
                format_runs = [r for r in runs["lint"] if "git diff --exit-code" in r]
                self.assertEqual(bool(format_runs), bool(packs.command(pack, "format")))
                for job, body in ci["jobs"].items():
                    for step in body["steps"]:
                        self.assertNotIn("no stack pack", step.get("env", {}).get("MESSAGE", ""), job)
                        if "with" in step:
                            self.assertTrue(step["with"], job)
                            self.assertNotIn(None, step["with"].values(), job)

    def test_ci_package_manager_and_smoke_workflow_share_the_pack_versions(self):
        smoke = yaml.safe_load((ROOT / ".github/workflows/stack-packs.yml").read_text())["jobs"]["smoke"]["steps"]

        def given(steps, action, key):
            return [s["with"][key] for s in steps if s.get("uses", "").startswith(action)]

        for name in ("nestjs", "nextjs"):
            pack = self.packs()[name]
            pnpm, node = pack["toolchain"]["pnpm"], pack["toolchain"]["floor"][0]
            files = self.plan(pack)
            steps = [s for job in yaml.safe_load(files[".github/workflows/ci.yml"])["jobs"].values() for s in job["steps"]]
            with self.subTest(name):
                self.assertEqual(set(given(steps, "pnpm/action-setup@", "version")), {pnpm})
                self.assertEqual(set(given(steps, "actions/setup-node@", "node-version")), {node})
                self.assertEqual(given(smoke, "pnpm/action-setup@", "version"), [pnpm])
                self.assertEqual(given(smoke, "actions/setup-node@", "node-version"), [node])
                self.assertIn(["npm", "pkg", "set", f"packageManager=pnpm@{pnpm}"], pack["create"]["after"])
                self.assertIn("corepack enable", files["Dockerfile"])
                self.assertNotIn("npm install -g", files["Dockerfile"])
        self.assertIn("mkdir -p public", self.plan(self.packs()["nextjs"])["Dockerfile"])

    def test_smoke_workflow_sets_up_go_and_rust_as_the_packs_say(self):
        smoke = yaml.safe_load((ROOT / ".github/workflows/stack-packs.yml").read_text())["jobs"]["smoke"]
        self.assertLessEqual(set(self.packs()), set(smoke["strategy"]["matrix"]["pack"]))
        steps = {s.get("uses", s.get("name", "")).split("@")[0]: s for s in smoke["steps"]}
        go, rust = (self.packs()[name]["toolchain"]["floor"][0] for name in ("go", "rust"))
        self.assertEqual(steps["actions/setup-go"]["with"]["go-version"], go)
        self.assertIn(f"rustup toolchain install {rust} ", steps["Install the Rust toolchain"]["run"])

    def test_health_path_matches_pack(self):
        for name, pack in self.packs().items():
            if name in MOBILE_PACKS:
                self.assertNotIn("health", pack)
                continue
            files, path = self.plan(pack), pack["health"]["path"]
            for rel in HEALTH_FILES[name]:
                with self.subTest(pack=name, file=rel):
                    quoted = {
                        "fastapi": f'"{path}"',
                        "nestjs": f"'{path}'",
                        "nextjs": f'"../app{path}/route"',
                        "django": f'"{path}"' if "/tests/" in rel else f'"{path.lstrip("/")}"',
                        "rails": f'"{path}"',
                        "go": f'"GET {path}"' if rel.endswith("api.go") else f'"{path}"',
                        "rust": f'"{path}"',
                        "fastify": f"'{path}'",
                        "sveltekit": f"'{path}'",
                        "nuxt": f"'{path}'",
                        "angular": f"'{path}'",
                        "aspnet-core": f'"{path}"',
                        "laravel": f"'{path}'",
                    }
                    self.assertIn(quoted[name], files[rel])
            with self.subTest(pack=name, file="Dockerfile"):
                port, docker = pack["health"]["port"], files["Dockerfile"]
                check = next(line for line in docker.splitlines() if line.startswith("HEALTHCHECK"))
                # the image names the port and path, or its check reaches the path on PORT, which defaults to the port
                self.assertTrue(f"{port}{path}" in docker or (f"ENV PORT={port}\n" in docker and path in check), check)
                self.assertIn(f"EXPOSE {pack['health']['port']}\n", files["Dockerfile"])
        self.assertIn("app" + self.packs()["nextjs"]["health"]["path"] + "/route.ts", self.plan(self.packs()["nextjs"]))
        shopify = self.packs()["shopify-app"]  # React Router's flat routes: app/routes/healthz.ts serves /healthz
        self.assertIn("app/routes" + shopify["health"]["path"] + ".ts", self.plan(shopify))

    def test_shell_values_quoted(self):
        for name, pack in self.packs().items():
            files = self.plan(pack)
            targets = dict(re.findall(r"(?m)^([a-z][a-z0-9]*):(?: ## .*)?\n\t(.+)$", files["Makefile"]))
            targets.pop("setup", None)
            compose = {
                n: targets.pop(n) for n in ("services", "up", "down", "ps", "logs", "reset", "rebuild", "help") if n in targets
            }  # docker-compose.yml (F10/F11), help
            self.assertEqual(targets.pop("coverage", None), shlex.join(pack["coverage"]["run"]))  # then the check
            targets_and_gate = {*targets, "coverage", *compose}
            want = {
                n: packs.command(pack, n)
                for n in ("install", "dev", "test", "lint", "format", "typecheck", "build", "e2e", "seed", "migrate", "migration", "shell")
            }
            jobs = {j["name"]: j for j in yaml.safe_load(files["lefthook.yml"])["pre-commit"]["jobs"]}
            with self.subTest(pack=name):
                self.assertEqual(targets, {n: c for n, c in want.items() if c})
                self.assertIn(f"\t{packs.command(pack, 'install')}\n", files["Makefile"])
                phony = next(line for line in files["Makefile"].splitlines() if line.startswith(".PHONY:"))
                self.assertEqual(set(phony.split()[1:]), {"setup", *targets_and_gate})
                for n in ("format", "lint"):
                    self.assertEqual(jobs.get(n, {}).get("run"), want[n] or None, n)
                for var, n in (("FORMAT_CMD", "format"), ("LINT_CMD", "lint"), ("TEST_CMD", "test")):
                    self.assertIn(f'{var}="{want[n]}"\n', files[".claude/hooks/commands.sh"])

    def test_dockerfile_only_when_f11_asks_for_one_per_app(self):
        options = questions()["F11"]["options"]
        for name, pack in self.packs().items():
            for option in options:
                with self.subTest(pack=name, option=option):
                    files = self.plan(pack, F11=option)
                    want = option == options[0] and name not in MOBILE_PACKS  # an app on a phone has no image
                    self.assertEqual("Dockerfile" in files, want)
                    self.assertEqual(".dockerignore" in files, want)
                    if want:
                        self.assertRegex(files["Dockerfile"], r"(?m)^USER (?!root)\S+$")
                        ignored = files[".dockerignore"].splitlines()
                        for entry in ("**/.env", "**/.env.*", "!**/.env.example", ".git", "**/*.pem", "**/*.key"):
                            self.assertIn(entry, ignored)
                        self.assertFalse({".env", ".env.*"} & set(ignored), "root-only patterns miss nested files")
                        self.assertLess(ignored.index("**/.env.*"), ignored.index("!**/.env.example"))

    def test_every_pack_ships_a_gitignore_that_ignores_secrets(self):
        extra = {
            # #148: Celery's beat writes its schedule into the app's folder
            "fastapi": {".venv/", "__pycache__/", ".pytest_cache/", ".mypy_cache/", ".ruff_cache/", "celerybeat-schedule*"},
            "nestjs": {"node_modules/", "dist/", "coverage/"},
            "nextjs": {"node_modules/", ".next/", "out/", "next-env.d.ts"},
            "django": {".venv/", "__pycache__/", ".mypy_cache/", "db.sqlite3", "celerybeat-schedule*"},
            "rails": {"/.bundle", "/log/*", "/tmp/*", "/config/*.key"},
            "spring-boot": {"target/", "HELP.md"},
            "spring-boot-kotlin": {"target/", "HELP.md"},
            "react-vite": {"node_modules", "dist", "*.local"},
            "vue-vite": {"node_modules", "dist", "*.local", "*.tsbuildinfo"},
            "fastify": {"node_modules/", "dist/", "coverage/"},
            "sveltekit": {"node_modules", "coverage", "/.svelte-kit", "/build"},
            "nuxt": {"node_modules", "coverage", ".nuxt", ".output"},
            "angular": {"/node_modules", "/dist", "/coverage", "/.angular/cache"},
            "go": {"/app"},
            "rust": {"/target"},
            "expo": {"node_modules/", ".expo/", "dist/", "coverage/", "*.jks", "*.p8", "*.p12", "*.mobileprovision"},
            "flutter": {".dart_tool/", "/build/", "/coverage/", "*.jks", "*.p8", "*.p12", "*.mobileprovision"},
            "aspnet-core": {"bin/", "obj/", "publish/", "TestResults/", "local.db"},
            "laravel": {"/vendor/", "/storage/*.key", "/public/storage", "/auth.json"},
            "native-mobile": {".gradle/", "build/", "local.properties", "ios/App.xcodeproj/", ".build/", "*.jks", "*.p8", "*.p12"},
            "shopify-app": {"node_modules", "/build", "/coverage", "/prisma/dev.sqlite", ".shopify/*"},
        }
        for name, pack in self.packs().items():
            with self.subTest(pack=name):
                lines = self.plan(pack)[".gitignore"].splitlines()
                self.assertLessEqual({".env", ".env.*", "!.env.example"} | extra[name], set(lines))

    def test_conventions_skill_points_to_the_stack_doc(self):
        for name, pack in self.packs().items():
            with self.subTest(pack=name):
                files = self.plan(pack)
                self.assertIn("docs/stack-conventions.md", files)
                skill = files[".claude/skills/project-conventions/SKILL.md"]
                self.assertIn("`docs/stack-conventions.md`", skill)
                self.assertNotIn("no stack pack sets them", skill)
                for doc in ("CLAUDE.md", "README.md"):
                    self.assertIn("make test", files[doc])
                if name in MOBILE_PACKS:  # the README says where the app runs and how it reaches the backend
                    self.assertIn("http://10.0.2.2:8000", files["README.md"])
                else:
                    self.assertIn(f"{pack['health']['port']}{pack['health']['path']}", files["README.md"])

    def test_batch_2_ci_sets_up_the_toolchain_and_needs_no_hand_edits(self):
        n2 = yaml.safe_load((ROOT / "defaults" / "house-defaults.yaml").read_text())["b11"]["N2"]
        setup = {
            "django": "astral-sh/setup-uv@",
            "rails": "ruby/setup-ruby@d04e0ade5751d863a3a446549819cebffb0a6973",
            "spring-boot": "actions/setup-java@d1374f8ac74474200d16ef8ecee22c7ae7a51880",
            "react-vite": "actions/setup-node@",
        }
        for name, action in setup.items():
            pack = self.packs()[name]
            jobs = yaml.safe_load(self.plan(pack, N2=n2)[".github/workflows/ci.yml"])["jobs"]
            with self.subTest(pack=name):
                for job in ("lint", "typecheck", "unit-tests"):
                    steps = jobs[job]["steps"]
                    uses = [i for i, s in enumerate(steps) if s.get("uses", "").startswith(action)]
                    self.assertEqual(len(uses), 1, job)
                    self.assertLess(uses[0], next(i for i, s in enumerate(steps) if s.get("name") == "Install"), job)
                # #25: under the default N2 no step asks for a hand edit, the security job included
                stubbed = {j for j, body in jobs.items() for s in body["steps"] if "MESSAGE" in s.get("env", {})}
                self.assertEqual(stubbed, set())

    def test_go_and_rust_ci_set_up_the_toolchain_and_need_no_hand_edits(self):
        n2 = yaml.safe_load((ROOT / "defaults" / "house-defaults.yaml").read_text())["b11"]["N2"]
        setup_go = "actions/setup-go@d8cbb8045d7f43706b9177cceb36c1f91a6644d5"
        golangci = "golangci/golangci-lint-action@7ea8a6a1a5d2fe712d3dd4b2c555144a110eb5b6"
        for name in ("go", "rust"):
            pack = self.packs()[name]
            files = self.plan(pack, N2=n2, J1=J1_OPTIONS[2])
            jobs = yaml.safe_load(files[".github/workflows/ci.yml"])["jobs"]
            with self.subTest(pack=name):
                for job in ("lint", "typecheck", "unit-tests"):
                    steps = jobs[job]["steps"]
                    if name == "go":
                        setup = [i for i, s in enumerate(steps) if s.get("uses", "").startswith(setup_go)]
                        self.assertEqual(len(setup), 1, job)
                        want = {"go-version": pack["toolchain"]["floor"][0], "cache": True}
                        self.assertEqual(steps[setup[0]]["with"], want)
                    else:
                        setup = [i for i, s in enumerate(steps) if s.get("run", "").strip() == "rustup toolchain install"]
                        self.assertEqual(len(setup), 1, job)
                    first = next(i for i, s in enumerate(steps) if s.get("run", "").strip().startswith(name if name == "go" else "cargo"))
                    self.assertLess(setup[0], first, job)
                lint = jobs["lint"]["steps"]
                linters = [(job, s["with"]) for job, b in jobs.items() for s in b["steps"] if s.get("uses", "").startswith(golangci)]
                self.assertEqual(linters, [("lint", {"version": "v2.16.0", "install-only": True})] if name == "go" else [])
                if name == "go":
                    order = [s.get("uses", s.get("run", "")).strip() for s in lint]
                    self.assertLess(next(i for i, u in enumerate(order) if u.startswith(golangci)), order.index("golangci-lint run"))
                uses = [s.get("uses", "") for j, b in jobs.items() if j != "security" for s in b["steps"]]  # Semgrep uses uv
                self.assertFalse([u for u in uses if u.startswith(("actions/setup-node@", "astral-sh/setup-uv@"))])
                # #25: under the default N2 no step asks for a hand edit, the security job included
                stubbed = {j for j, body in jobs.items() for s in body["steps"] if "MESSAGE" in s.get("env", {})}
                self.assertEqual(stubbed, set())
        deny = json.loads(self.plan(self.packs()["rust"], J1=J1_OPTIONS[2])[SETTINGS])["sandbox"]["filesystem"]["denyWrite"]
        self.assertIn("./.cargo/config.toml", deny)

    def test_golangci_lint_version_is_the_same_everywhere(self):
        found = {}
        for rel in (
            "templates/common/.github/workflows/ci.yml.tmpl",
            ".github/workflows/stack-packs.yml",
            "data/repo-tools.yaml",  # what make setup and the install skill run
        ):
            text = (ROOT / rel).read_text()
            if rel == "data/repo-tools.yaml":
                text = re.split(r"\n  [a-z][a-z0-9-]*:\n", text.split("\n  golangci-lint:\n", 1)[1], maxsplit=1)[0]
                found[rel] = {f"v{v}" for v in re.findall(r"v?(\d+\.\d+\.\d+)", text)}
                continue
            pins = re.findall(r"install\.sh(?: \| sh -s --)? .*?(v\d+\.\d+\.\d+)", text)
            pins += re.findall(r"golangci-lint-action@[^\n]*\n(?:[^\n]*\n){0,3}?\s+version: (v\d+\.\d+\.\d+)", text)
            found[rel] = set(pins)
        self.assertEqual(found, {rel: {"v2.16.0"} for rel in found})

    def _run_generated(self, argv, **stubs):
        """Run `argv` in the generated repo with only the basic tools and `stubs` on PATH."""
        tools = self.ws / "tools"
        shutil.rmtree(tools, ignore_errors=True)
        tools.mkdir()
        # grep, awk, head: check-tools.sh's version check; uname, sed, rm: its install offer
        for name in ("bash", "sh", "dirname", "cat", "grep", "awk", "head", "uname", "sed", "rm", "mktemp"):
            (tools / name).symlink_to(shutil.which(name))
        (tools / "python3").symlink_to(sys.executable)
        for name, body in stubs.items():
            tool = tools / name.replace("_", "-")
            tool.write_text(f"#!/bin/sh\n{body}\n")
            tool.chmod(0o755)
        env = {"PATH": str(tools), "CLAUDE_PROJECT_DIR": str(argv[1])}
        return subprocess.run(argv[0], cwd=argv[1], env=env, input="{}", capture_output=True, text=True, timeout=60)

    def _write_go_repo(self):
        repo = self.ws / "gorepo"
        for rel, content in self.plan(self.packs()["go"]).items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(content)
        return repo

    def test_go_setup_stops_with_the_install_line_when_golangci_lint_is_missing(self):
        repo = self._write_go_repo()
        # `make setup` runs ./setup, which installs mise's tools and then runs this check (setup_files.py)
        argv = ([shutil.which("sh"), "scripts/check-tools.sh"], repo)
        done = self._run_generated(argv, go="echo go version go99.0.0", claude="exit 1", lefthook="exit 0")
        self.assertIn("Also not installed: golangci-lint, for make lint", done.stdout)  # optional: only make lint needs it
        self.assertIn("`make setup YES=1` installs it", done.stdout)
        self.assertIn("golangci-lint/v2.16.0/install.sh", done.stdout)  # offered: the pinned script, checked by hash
        self.assertNotRegex(done.stdout, r"\|\s*(ba)?sh\b")  # nothing downloaded is piped into a shell
        done = self._run_generated(argv, go="echo go version go99.0.0", claude="exit 1", lefthook="exit 0", golangci_lint="exit 0")
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("install.sh", done.stdout)

    def test_go_lint_hook_says_how_to_install_a_missing_golangci_lint(self):
        repo = self._write_go_repo()
        argv = ([shutil.which("bash"), str(repo / ".claude/hooks/lint.sh")], repo)
        done = self._run_generated(argv)
        self.assertEqual(done.returncode, 2, done.stderr)  # like any failing lint command
        self.assertIn("`make setup YES=1`", done.stderr)
        self.assertNotIn("command not found", done.stderr)
        done = self._run_generated(argv, golangci_lint="echo real lint output; exit 1")
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stderr, "real lint output\n")
        commands = repo / ".claude/hooks/commands.sh"
        commands.write_text(commands.read_text().replace('LINT_CMD="golangci-lint run"', 'LINT_CMD="true"'))
        self.assertEqual(self._run_generated(argv).returncode, 0)  # the team chose another linter

    def test_ruby_and_java_setup_use_the_pack_floor(self):
        cases = (
            ("rails", "ruby/setup-ruby@", {"ruby-version": "3.3", "bundler-cache": True}),
            ("spring-boot", "actions/setup-java@", {"distribution": "temurin", "java-version": "25", "cache": "maven"}),
        )
        for name, action, want in cases:
            pack = self.packs()[name]
            jobs = yaml.safe_load(self.plan(pack)[".github/workflows/ci.yml"])["jobs"]
            given = [s["with"] for body in jobs.values() for s in body["steps"] if s.get("uses", "").startswith(action)]
            with self.subTest(name):
                self.assertEqual(given, [want] * 3)

    def test_unit_tests_get_a_database_where_they_read_database_url(self):
        # #97: FastAPI and Django fell back to SQLite in CI, though their tests say CI gives them its database
        for name, pack in self.packs().items():
            jobs = yaml.safe_load(self.plan(pack)[".github/workflows/ci.yml"])["jobs"]
            with self.subTest(pack=name):
                with_db = {j for j, body in jobs.items() if "services" in body or "env" in body}
                self.assertEqual(with_db, {"unit-tests"} if name in ("rails", "fastapi", "django") else set())
        jobs = yaml.safe_load(self.plan(self.packs()["rails"])[".github/workflows/ci.yml"])["jobs"]
        postgres = jobs["unit-tests"]["services"]["postgres"]
        self.assertEqual(postgres["image"], "postgres:18-alpine")
        self.assertIn("pg_isready", postgres["options"])
        url = "postgres://postgres:{}@localhost:5432/{}".format(postgres["env"]["POSTGRES_PASSWORD"], postgres["env"]["POSTGRES_DB"])
        self.assertEqual(jobs["unit-tests"]["env"], {"DATABASE_URL": url})
        self.assertEqual(postgres["ports"], ["5432:5432"])

    def test_the_type_check_job_says_when_the_build_checks_the_types(self):
        for name, pack in self.packs().items():
            job = yaml.safe_load(self.plan(pack)[".github/workflows/ci.yml"])["jobs"]["typecheck"]
            built = not packs.command(pack, "typecheck")
            with self.subTest(pack=name):
                self.assertEqual(job["name"], "Type check (the build checks the types)" if built else "Type check")
                self.assertEqual(job["steps"][-1]["run"].strip(), packs.command(pack, "build" if built else "typecheck"))
        jobs = yaml.safe_load(self.plan(self.packs()["react-vite"])[".github/workflows/ci.yml"])["jobs"]
        self.assertEqual(jobs["typecheck"]["steps"][-1]["run"].strip(), "pnpm exec tsc -b")  # its own type check, not the build

    def test_only_the_rails_readme_says_the_tests_need_postgres(self):
        for name, pack in self.packs().items():
            readme = self.plan(pack)["README.md"]
            with self.subTest(pack=name):
                check = self.assertIn if name == "rails" else self.assertNotIn
                check("The tests need PostgreSQL", readme)
                check("`DATABASE_URL`", readme)

    def test_claude_md_says_what_build_and_typecheck_check(self):
        for name, pack in self.packs().items():
            text = self.plan(pack)["CLAUDE.md"]
            build, typecheck = packs.command(pack, "build"), packs.command(pack, "typecheck")
            with self.subTest(pack=name):
                self.assertEqual("The build also checks types." in text, bool(build and not typecheck))
                if name == "rails":
                    self.assertIn("- `make typecheck`: load every file", text)
                    self.assertNotIn("check types", text)
                elif typecheck:
                    self.assertIn("- `make typecheck`: check types.", text)

    def test_readme_names_the_toolchain_manifest_and_add_command(self):
        cases = {
            "python-uv": ("pyproject.toml", "uv add"),
            "node-pnpm": ("package.json", "pnpm add"),
            "ruby-bundler": ("Gemfile", "bundle add"),
            "java-maven": ("mvnw", None),  # the pack writes pom.xml itself; the generator writes mvnw
            "go": ("go.mod", "go get"),
            "rust-cargo": ("Cargo.toml", "cargo add"),
            "flutter": ("pubspec.yaml", "flutter pub add"),
            "dotnet": ("src/Api/Api.csproj", "dotnet add package"),
            "php-composer": ("composer.json", "composer require"),
            "native-mobile": (None, None),
        }
        for name, pack in self.packs().items():
            manifest, add = cases[pack["toolchain"]["name"]]
            readme = self.plan(pack, J1=J1_OPTIONS[2])["README.md"]
            with self.subTest(pack=name):
                # #99: a teammate cloning the repo never needs the "the app was not created" step
                self.assertNotIn("the app was not created", readme)
                self.assertNotIn("here yet", readme)
                self.assertIsNone(re.search(r"(?<!`)``(?!`)", readme))  # no empty inline code (a ``` fence is fine)
                if add:
                    self.assertIn(f"one of them, such as `{add}`, fails", readme)
                else:
                    self.assertIn("one of them fails", readme)

    def test_batch_2_pack_files_render(self):
        stacks = (
            ("Django", "backend", "slotwise-api"),
            ("Ruby on Rails", "backend", "slotwise-api"),
            ("Spring Boot", "backend", "slotwise-api"),
            ("React + Vite SPA", "web", "slotwise-web"),
        )
        for stack, kind, name in stacks:

            def one_repo(d, stack=stack, kind=kind, name=name):
                if kind == "backend":
                    fit_backend(d["answers"], stack)
                else:
                    d["answers"]["C2"]["value"] = stack
                d["repos"] = [{"name": name, "kind": kind, "stack": stack, "path": name}]

            with self.subTest(stack):
                shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)
                shutil.rmtree(self.ws / name, ignore_errors=True)
                self.edit(one_repo)
                self.run_gen()
                for rel in ("Dockerfile", "docs/stack-conventions.md"):
                    self.assertNotIn("{{", (self.ws / name / rel).read_text(), rel)
                if stack == "Ruby on Rails":
                    self.assertIn("DATABASE_URL", (self.ws / name / "docs/stack-conventions.md").read_text())


K1_NO_PRACTICE = ["API reference (OpenAPI + Scalar / Redoc)", "Glossary (GLOSSARY.md)", "Release notes", "CHANGELOG"]


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class EngineeringPracticeTest(unittest.TestCase):
    """CODEOWNERS, .editorconfig, Renovate / Dependabot, runbooks, handover and the CLAUDE.md lines."""

    setUp = RealTemplatesTest.setUp
    run_gen = RealTemplatesTest.run_gen
    edit = RealTemplatesTest.edit
    gen = CiTemplatesTest.gen
    has = CiTemplatesTest.has

    def read(self, rel, repo="slotwise-api"):
        return (self.ws / repo / rel).read_text()

    def own_product(self):
        def fn(d):
            d["answers"]["A13"]["value"] = "Our own product"
            for qid in ("A14", "A16", "A17"):
                d["answers"].pop(qid, None)
            d["answers"]["K1"]["value"] = K1_NO_PRACTICE

        self.edit(fn)
        self.run_gen()

    # ---- CODEOWNERS, .editorconfig

    def test_codeowners_when_i10_is_set_with_a_placeholder_owner(self):
        self.run_gen()
        text = self.read("CODEOWNERS")
        self.assertRegex(text, r"(?m)^\* @\S*TODO\S*")
        self.assertIn("replace", text.lower())

    def test_no_codeowners_without_i10(self):
        self.gen(I10=None)
        self.assertFalse(self.has("CODEOWNERS"))

    def test_editorconfig_and_gitattributes_always(self):
        # The day-one research (docs/research/2026-12-27-day-one-expectations.md): every repo, whatever I11 says,
        # with each language's indent matching its formatter, and LF line endings kept by git.
        for choice in ("mise (.tool-versions) + committed lockfiles + .editorconfig", "None"):
            with self.subTest(choice):
                shutil.rmtree(self.ws / "slotwise-api", ignore_errors=True)
                self.gen(I11=choice)
                text = self.read(".editorconfig")
                self.assertIn("root = true", text)
                self.assertIn("[*.{py,pyi}]\nindent_size = 4", text)
                self.assertIn("[*.go]\nindent_style = tab", text)
                self.assertIn("* text=auto eol=lf", self.read(".gitattributes"))

    # ---- dependency updates

    def test_renovate_json_parses(self):
        self.run_gen()
        cfg = json.loads(self.read("renovate.json"))
        self.assertTrue(cfg["$schema"].startswith("https://docs.renovatebot.com/"))
        self.assertIn("config:recommended", cfg["extends"])
        self.assertIn("schedule:weekly", cfg["extends"])
        self.assertEqual(cfg["minimumReleaseAge"], "14 days")  # Renovate's advice for automerged third-party updates
        self.assertEqual(cfg["internalChecksFilter"], "strict")  # no PR or automerge before the age check passes
        rules = cfg["packageRules"]
        patch = [r for r in rules if r["matchUpdateTypes"] == ["patch"]]
        minor = [r for r in rules if r["matchUpdateTypes"] == ["minor"]]
        self.assertEqual(len(patch), 1)
        self.assertEqual(len(minor), 1)
        self.assertIs(patch[0]["automerge"], True)
        self.assertTrue(patch[0]["groupName"])
        self.assertTrue(minor[0]["groupName"])
        self.assertNotEqual(patch[0]["groupName"], minor[0]["groupName"])  # a group automerges only if every update in it does
        self.assertFalse(minor[0].get("automerge"))
        self.assertFalse(self.has(".github/dependabot.yml"))

    def test_dependabot_yml_parses(self):
        self.gen(I12="Dependabot")
        cfg = yaml.safe_load(self.read(".github/dependabot.yml"))
        self.assertEqual(cfg["version"], 2)
        self.assertTrue(cfg["updates"])
        for u in cfg["updates"]:
            self.assertEqual(u["schedule"]["interval"], "weekly")
            self.assertTrue(u["package-ecosystem"] and (u.get("directory") or u.get("directories")))
            self.assertIn("patterns", next(iter(u["groups"].values())))
        self.assertFalse(self.has("renovate.json"))

    def test_manual_updates_render_neither(self):
        self.gen(I12="Manual")
        self.assertFalse(self.has("renovate.json"))
        self.assertFalse(self.has(".github/dependabot.yml"))

    # ---- runbooks and handover

    def test_runbooks_when_k6_is_set(self):
        self.run_gen()
        self.assertIn("Severity", self.read("docs/runbooks/incident.md"))
        self.assertIn("Postmortem", self.read("docs/runbooks/postmortem-template.md"))

    def test_runbooks_follow_k6_or_k1(self):
        cases = [(None, K1_NO_PRACTICE, False), (None, K1_NO_PRACTICE + ["Runbooks (deploy, rollback, incidents)"], True)]
        for k6, k1, want in cases:
            with self.subTest(k1=k1):
                shutil.rmtree(self.ws / "slotwise-api", ignore_errors=True)
                self.gen(K6=k6, K1=k1)
                self.assertEqual(self.has("docs/runbooks/incident.md"), want)
                self.assertEqual(self.has("docs/runbooks/postmortem-template.md"), want)

    def test_handover_only_for_client_projects(self):
        self.run_gen()
        text = self.read("docs/handover.md")
        for answer in ("A14", "A16", "A17"):
            self.assertIn(self.profile_value(answer), text)
        shutil.rmtree(self.ws / "slotwise-api")
        self.own_product()
        self.assertFalse(self.has("docs/handover.md"))

    def test_handover_for_an_own_product_when_k1_asks_for_the_guide(self):
        def fn(d):
            d["answers"]["A13"]["value"] = "Our own product"
            for qid in ("A14", "A16", "A17"):
                d["answers"].pop(qid, None)

        self.edit(fn)
        self.run_gen()
        self.assertTrue(self.has("docs/handover.md"))  # K1 still lists "Technical handover guide"
        self.assertNotIn("None", self.read("docs/handover.md"))

    def profile_value(self, qid):
        return yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())["answers"][qid]["value"]

    # ---- CLAUDE.md lines

    def test_claude_md_prints_g9_and_h11_and_a12_only_off_standalone(self):
        self.run_gen()
        text = self.read("CLAUDE.md")
        self.assertIn(self.profile_value("G9"), text)
        self.assertIn(H11_TEXT, text)
        self.assertNotIn("Platform", text)
        shutil.rmtree(self.ws / "slotwise-api")

        def slack(d):
            a = d["answers"]
            a["A12"]["value"] = ["Slack app"]
            a["P1"] = {"value": "Public listing in the platform's store", "source": "user"}
            a["P2"] = {"value": "No UI (bot or background sync only)", "source": "user"}
            a["P3"] = {"value": "Free", "source": "user"}
            a["P20"] = {"value": ["Slash commands"], "source": "user"}

        self.edit(slack)
        self.run_gen()
        text = self.read("CLAUDE.md")
        self.assertIn("Slack app", text)
        self.assertIn("Platform", text)

    def test_default_k1_gives_handover_and_runbooks_even_to_an_own_product(self):
        # K1's default includes the handover guide and runbooks, so "Our own product" still gets them unless K1 is changed
        def fn(d):
            d["answers"]["A13"]["value"] = "Our own product"
            for qid in ("A14", "A16", "A17", "K6"):
                d["answers"].pop(qid, None)

        self.edit(fn)
        self.run_gen()
        self.assertTrue(self.has("docs/handover.md"))
        self.assertTrue(self.has("docs/runbooks/incident.md"))
        self.assertTrue(self.has("docs/runbooks/postmortem-template.md"))

    def test_switching_to_dependabot_reports_renovate_json_as_stale_and_keeps_it(self):
        first = self.run_gen()
        self.assertTrue(all(r["stale"] == [] for r in first["repos"]))
        self.edit(lambda d: d["answers"]["I12"].update(value="Dependabot"))
        report = self.run_gen()
        for repo in report["repos"]:
            self.assertEqual(repo["stale"], ["renovate.json"], repo["name"])
        self.assertTrue(self.has("renovate.json"))
        self.assertTrue(self.has(".github/dependabot.yml"))
        again = self.run_gen()  # it is reported until the person deletes it
        self.assertEqual(again["repos"][0]["stale"], ["renovate.json"])
        (self.ws / "slotwise-api/renovate.json").unlink()
        self.assertEqual(self.run_gen()["repos"][0]["stale"], [])

    def test_claude_md_definition_of_done_is_skipped_without_h11(self):
        self.gen(H11=None)
        self.assertNotIn("Definition of done", self.read("CLAUDE.md"))


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class CliTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.ws = Path(self._tmp.name)
        self.profile = self.ws / "project-profile.yaml"
        shutil.copy(FIXTURES / "profile-approved.yaml", self.profile)

    def run_cli(self, *extra):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPTS / "generate.py"), "--profile", str(self.profile), "--out", str(self.ws), *extra],
            capture_output=True,
            text=True,
        )

    def test_prints_report_json_and_exits_0(self):
        # the default --root is the real plugin; its templates folder may not exist yet, which is fine
        p = self.run_cli()
        self.assertEqual(p.returncode, 0, p.stderr)
        report = json.loads(p.stdout)
        self.assertEqual(set(report), {"repos", "prose"})
        self.assertEqual(set(report["repos"][0]), {"name", "path", "existed", "written", "kept", "new", "skipped", "stale"})

    def test_bad_manifest_exits_1_with_message(self):
        self.assertEqual(self.run_cli().returncode, 0)
        (self.ws / "slotwise-api/.buildstrata/manifest.json").write_text("{nope")
        p = self.run_cli()
        self.assertEqual(p.returncode, 1)
        self.assertIn("manifest.json", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_malformed_or_unreadable_manifest_exits_1_and_writes_nothing(self):
        self.assertEqual(self.run_cli().returncode, 0)
        manifest = self.ws / "slotwise-api/.buildstrata/manifest.json"

        def refused():
            p = self.run_cli()
            self.assertEqual(p.returncode, 1)
            self.assertEqual(p.stdout, "")
            self.assertIn("manifest.json", p.stderr)
            self.assertNotIn("Traceback", p.stderr)

        for bad in (b"[]", b'{"files": []}', b"\xff\xfe"):
            with self.subTest(bad=bad):
                manifest.write_bytes(bad)
                refused()
                self.assertEqual(manifest.read_bytes(), bad)
        with self.subTest("unreadable"):
            if not hasattr(os, "geteuid") or os.geteuid() == 0:
                self.skipTest("root reads any file")
            manifest.chmod(0)
            self.addCleanup(manifest.chmod, 0o644)
            refused()

    def test_exits_1_with_problems_on_stderr(self):
        text = self.profile.read_text().replace("status: approved", "status: draft")
        self.profile.write_text(text)
        p = self.run_cli()
        self.assertEqual(p.returncode, 1)
        self.assertEqual(p.stdout, "")
        self.assertIn("status", p.stderr)


if __name__ == "__main__":
    unittest.main()


SKILL_DIRS = [ROOT / "templates" / "common" / ".claude" / "skills", ROOT / "templates" / "holds" / "backend" / ".claude" / "skills"]
PROJECT_SKILLS = [
    "build-feature",
    "db-migration",
    "impact-check",
    "new-adr",
    "project-conventions",
    "release-check",
    "requirements-lifecycle",
]
BACKEND_ONLY = {"db-migration"}
SUPERPOWERS_ORDER = [  # docs/workflow.md, "After setup"
    "superpowers:brainstorming",
    "superpowers:writing-plans",
    "superpowers:subagent-driven-development",
    "superpowers:test-driven-development",
    "superpowers:verification-before-completion",
    "superpowers:requesting-code-review",
    "superpowers:finishing-a-development-branch",
]
MERGE_DEPLOYS_PROD = "Merge to main deploys prod"
A6_FOLDERS, A6_FILE, A6_TRACKER = (
    "docs/todo -> in-progress -> completed folders",
    "docs/REQUIREMENTS.md with IDs",
    "Jira / Linear only",
)
STATUS_FOLDERS = ["docs/requirements/todo", "docs/requirements/in-progress", "docs/requirements/completed"]


def skill_frontmatter(text: str) -> dict:
    head, sep, _ = text.partition("\n---\n")
    if not text.startswith("---\n") or not sep:
        raise AssertionError("no YAML frontmatter")
    return yaml.safe_load(head[4:])


def section(text: str, start: str, end: str | None = None) -> str:
    """The text from the line holding `start` up to the next line starting with `end` (or the end)."""
    i = text.index(start)
    j = text.find(end, i + len(start)) if end else -1
    return text[i : j if j >= 0 else len(text)]


class ProjectSkillsTest(unittest.TestCase):
    """The 7 project skills under `.claude/skills/` of the generated repos."""

    def profile(self, **answers) -> dict:
        """The fixture profile with answers replaced; a value of None removes the answer."""
        data = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        for qid, value in answers.items():
            if value is None:
                data["answers"].pop(qid, None)
            else:
                data["answers"][qid] = {"value": value, "source": "user"}
        return data

    def skill(self, name: str, **answers) -> str:
        from render import render

        tpl = next(d / name / "SKILL.md.tmpl" for d in SKILL_DIRS if (d / name / "SKILL.md.tmpl").is_file())
        repo = {"name": "slotwise-api", "kind": "backend", "stack": "FastAPI", "path": "slotwise-api"}
        return render(tpl.read_text(), self.profile(**answers), name=str(tpl), repo=repo)

    def test_project_skills_frontmatter_and_length(self):
        for repo in REPOS:
            skills = GOLDEN / repo / ".claude" / "skills"
            want = [s for s in PROJECT_SKILLS if repo == "slotwise-api" or s not in BACKEND_ONLY]
            self.assertEqual(sorted(p.name for p in skills.iterdir()), want, repo)
            for name in want:
                with self.subTest(repo=repo, skill=name):
                    text = (skills / name / "SKILL.md").read_text()
                    fm = skill_frontmatter(text)
                    self.assertEqual(set(fm), {"name", "description"})
                    self.assertEqual(fm["name"], name)
                    self.assertTrue(fm["description"].startswith("Use when"), fm["description"])
                    self.assertLessEqual(len(fm["description"]), 1024)
                    self.assertLessEqual(len(text.splitlines()), 60)
                    self.assertNotIn("{{", text)

    def test_every_skill_renders_with_only_the_always_asked_answers_missing(self):
        gone = dict.fromkeys(
            ["A6", "B2", "D3", "H1", "H1b", "H1c", "H2", "H3", "H4", "H5", "H8", "H9", "H11", "I1", "I2", "I3", "I5", "I6"]
            + ["J5", "M6", "N4", "N6", "N7", "N8", "D15"]
        )
        for name in PROJECT_SKILLS:
            with self.subTest(name):
                text = self.skill(name, **gone)
                if name == "db-migration":
                    self.assertEqual(text.strip(), "")
                    continue
                fm = skill_frontmatter(text)
                self.assertEqual(fm["name"], name)
                self.assertLessEqual(len(text.splitlines()), 60)

    def test_every_variant_stays_under_60_lines(self):
        q = questions()
        for qid in ("A6", "H5", "I6", "J5", "J7", "N4", "N7"):
            for option in q[qid]["options"]:
                for name in PROJECT_SKILLS:
                    with self.subTest(qid=qid, option=option, skill=name):
                        text = self.skill(name, **{qid: option})
                        self.assertLessEqual(len(text.splitlines()), 60)
                        self.assertTrue(skill_frontmatter(text)["description"].startswith("Use when"))

    def test_db_migration_only_with_d3_and_uses_n6_n8(self):
        self.assertEqual(self.skill("db-migration", D3=None).strip(), "")
        text = self.skill("db-migration")
        q = questions()
        self.assertIn(q["N6"]["options"][0], text)
        self.assertIn(q["N8"]["options"][0], text)
        self.assertIn("expand", text.lower())
        self.assertIn("contract", text.lower())
        self.assertIn("backup", text.lower())
        bare = self.skill("db-migration", N6=None, N8=None)
        self.assertNotIn(q["N6"]["options"][0], bare)

    def test_impact_check_uses_grep(self):
        """ADR 0035: no code-intelligence MCP; the list comes from grep."""
        text = self.skill("impact-check")
        self.assertNotIn("get_impact_radius", text)
        self.assertIn("grep", text)

    def test_build_feature_names_the_superpowers_steps_in_workflow_order(self):
        text = self.skill("build-feature")
        at = [text.find(s) for s in SUPERPOWERS_ORDER]
        self.assertNotIn(-1, at, dict(zip(SUPERPOWERS_ORDER, at, strict=True)))
        self.assertEqual(at, sorted(at))
        for project_skill in ("requirements-lifecycle", "impact-check", "new-adr", "db-migration"):
            self.assertIn(project_skill, text)
        self.assertNotIn("db-migration", self.skill("build-feature", D3=None))
        self.assertNotIn("Each step is a Superpowers skill", text)

    def test_build_feature_step_numbers_follow_the_workflow(self):
        text = self.skill("build-feature")
        for number, name in (
            (2, "brainstorming"),
            (3, "writing-plans"),
            (4, "using-git-worktrees"),
            (5, "test-driven-development"),
            (6, "verification-before-completion"),
            (7, "requesting-code-review"),
            (8, "finishing-a-development-branch"),
        ):
            self.assertIn(f"\n{number}. `superpowers:{name}`", text, name)
        self.assertIn("superpowers:systematic-debugging", text)

    def test_build_feature_step_2_adds_the_spec_sections(self):
        """ADR 0049: buildstrata:spec-template adds the criteria to the brainstorming spec before approval."""
        step = section(self.skill("build-feature"), "\n2. ", "\n3. ")
        self.assertLess(step.index("superpowers:brainstorming"), step.index("buildstrata:spec-template"))
        self.assertLess(step.index("buildstrata:spec-template"), step.index("buildstrata:discuss"))
        self.assertIn("spec_check.py", step)
        self.assertIn("`Open:`", step)
        for name in ("Requirement", "Acceptance criteria", "Roles", "Compliance", "AC-"):
            self.assertIn(name, step, "the fallback without the plugin names the sections")

    def test_build_feature_wires_the_batch_1_skills(self):
        """#173 batch 1: ui-spec before planning, plan-check after it, chrome-verify with a web app, archive last."""
        text = self.skill("build-feature")
        step2 = section(text, "\n2. ", "\n3. ")
        self.assertLess(step2.index("buildstrata:discuss"), step2.index("buildstrata:ui-spec"))
        self.assertIn("`Touches:` includes UI", step2[: step2.index("buildstrata:ui-spec")])
        step3 = section(text, "\n3. ", "\n4. ")
        self.assertLess(step3.index("superpowers:writing-plans"), step3.index("buildstrata:plan-check"))
        step6 = section(text, "\n6. ", "\n7. ")
        self.assertIn("buildstrata:chrome-verify", step6)
        self.assertNotIn("buildstrata:chrome-verify", self.skill("build-feature", C1="No"))
        step7 = section(text, "\n7. ", "\n8. ")
        self.assertLess(step7.index("superpowers:requesting-code-review"), step7.index("buildstrata:archive"))
        for n4 in ("Merge to main deploys prod", "Manual deploy from the pipeline"):
            step8 = self.skill("build-feature", N4=n4).split("\n8. ", 1)[1]
            self.assertIn("if `buildstrata:archive` has not run on this branch, run it first", step8[:200], n4)

    def test_build_feature_wires_the_batch_2_skills(self):
        """#173 batch 2: research before the spec is approved, api-contract for step 2c in multi-repo projects."""
        text = self.skill("build-feature")
        step2 = section(text, "\n2. ", "\n3. ")
        self.assertLess(step2.index("buildstrata:research"), step2.index("buildstrata:spec-template"))
        self.assertIn("2c. `buildstrata:api-contract`", step2)
        from render import render

        readme = render(
            (ROOT / "templates/common/README.md.tmpl").read_text(),
            self.profile(),
            name="README.md.tmpl",
            repo={"name": "slotwise-api", "kind": "api", "stack": "FastAPI", "path": "slotwise-api"},
        )
        self.assertIn("buildstrata:research", readme)
        self.assertIn("buildstrata:api-contract", readme)

    def test_verification_screenshots_are_git_ignored_with_a_web_app(self):
        from render import render

        tpl = ROOT / "templates/common/docs/superpowers/verification/screenshots/.gitignore.tmpl"
        repo = {"name": "slotwise-web", "kind": "web", "stack": "Next.js", "path": "slotwise-web"}
        text = render(tpl.read_text(), self.profile(C1="Yes"), name=str(tpl), repo=repo)
        self.assertEqual([x for x in text.splitlines() if x and not x.startswith("#")], ["*", "!.gitignore"])
        self.assertEqual(render(tpl.read_text(), self.profile(C1="No"), name=str(tpl), repo=repo).strip(), "")

    def test_readme_feature_guide_names_spec_template(self):
        from render import render

        tpl = ROOT / "templates" / "common" / "README.md.tmpl"
        repo = {"name": "slotwise-api", "kind": "backend", "stack": "FastAPI", "path": "slotwise-api"}
        option = questions()["J5"]["options"][1]  # Lite for bug fixes ...
        text = render(tpl.read_text(), self.profile(J5=option), name=str(tpl), repo=repo)
        guide = section(text, "## How we build a feature", "## Project documents")
        first = section(guide, "\n1. ", "\n2. ")
        self.assertIn("`buildstrata:spec-template`", first)
        self.assertLess(first.index("`buildstrata:spec-template`"), first.index("`buildstrata:discuss`"))
        self.assertNotIn("the spec goes in the PR description", guide)
        self.assertIn("the PR description links it", guide)

    def test_build_feature_rechecks_the_impact_list_at_verification(self):
        plain = section(self.skill("build-feature"), "6. ", "7. ")
        self.assertIn("impact-check", plain)
        self.assertIn("grep", plain)

    def test_build_feature_follows_j5(self):
        options = questions()["J5"]["options"]  # Full ..., Lite for ..., Lite only
        full, mixed, lite = (self.skill("build-feature", J5=o) for o in options)
        self.assertNotIn("Lite track", full)
        self.assertIn("Full flow", full)
        self.assertIn("Lite track", mixed)
        self.assertIn("Full flow", mixed)
        self.assertIn("Lite track", lite)
        self.assertNotIn("Full flow", lite)

    def test_build_feature_browser_check_follows_h5(self):
        h5 = questions()["H5"]["options"]  # per feature, per phase, UI phases, before release, No
        per_feature = self.skill("build-feature", H5=h5[0])
        self.assertIn("Browser check (", per_feature)
        self.assertIn("no UI", per_feature)
        for answer in h5[1:3]:
            with self.subTest(H5=answer):
                text = self.skill("build-feature", H5=answer)
                self.assertNotIn("Browser check (", text)
                self.assertIn(f"Browser checks: {answer}", text)
        for answer in (h5[3], "No", None):
            with self.subTest(H5=answer):
                self.assertNotIn("Browser check", self.skill("build-feature", H5=answer))

    def test_build_feature_points_to_the_api_contract_step_only_with_several_repos(self):
        b2 = questions()["B2"]["options"]
        self.assertIn("2c", self.skill("build-feature", B2=b2[1]))
        self.assertNotIn("2c", self.skill("build-feature", B2=b2[0]))

    def test_merge_to_main_deploys_prod_runs_release_check_before_the_merge(self):
        bf = self.skill("build-feature", N4=MERGE_DEPLOYS_PROD)
        step8 = section(bf, "8. ", "\n## ")
        self.assertIn("release-check", step8)
        self.assertIn("before the merge", step8)
        self.assertNotIn("before the merge", section(self.skill("build-feature"), "8. ", "\n## "))
        rc = self.skill("release-check", N4=MERGE_DEPLOYS_PROD)
        self.assertIn("before each merge to main", skill_frontmatter(rc)["description"])
        self.assertIn("before each merge to main", section(rc, "# Release check", "## "))
        self.assertNotIn("merge to main", skill_frontmatter(self.skill("release-check"))["description"])

    def test_merge_to_main_deploys_prod_marks_requirements_completed_in_the_pr_like_requirements_lifecycle(self):
        for a6 in (A6_FOLDERS, A6_FILE, A6_TRACKER):
            with self.subTest(A6=a6):
                rc = self.skill("release-check", N4=MERGE_DEPLOYS_PROD, A6=a6)
                before = section(rc, "## Before", "## ")
                self.assertNotIn("after the merge", before, "a status edit after the merge is a second production deploy")
                self.assertIn("marked completed in this PR", before)
                self.assertIn("requirements-lifecycle", before)

    def test_release_check_says_before_the_deploy_when_there_may_be_no_tag(self):
        n4 = questions()["N4"]["options"]
        for option in [o for o in n4 if o != MERGE_DEPLOYS_PROD] + [None]:
            with self.subTest(N4=option):
                text = self.skill("release-check", N4=option)
                self.assertIn("every other line is ticked before the deploy", text)
                self.assertNotIn("before the tag", text)

    def test_requirements_lifecycle_holds_back_every_kind_of_requirement_entry(self):
        for a6 in (A6_FOLDERS, A6_FILE, A6_TRACKER):
            with self.subTest(A6=a6):
                text = self.skill("requirements-lifecycle", A6=a6)
                self.assertIn("Add no requirement entry (row, file or issue) and no code", text)
                self.assertNotIn("Add no row", text)

    def test_release_check_uses_n4_n7_h11_when_set(self):
        q = questions()
        text = self.skill("release-check")
        for qid in ("N4", "N7"):
            self.assertIn(q[qid]["options"][0], text, qid)
        self.assertIn(H11_TEXT, text)
        bare = self.skill("release-check", N4=None, N7=None, H11=None)
        for gone in (q["N4"]["options"][0], q["N7"]["options"][0], H11_TEXT):
            self.assertNotIn(gone, bare)

    def test_release_check_follows_each_n7_option(self):
        semantic, dated, none = questions()["N7"]["options"]
        self.assertIn("version bump", self.skill("release-check", N7=semantic))
        text = self.skill("release-check", N7=dated)
        self.assertIn(dated, text)
        self.assertNotIn("version bump", text)
        self.assertIn("release notes describe", text)
        text = self.skill("release-check", N7=none)
        for gone in ("Versions and release notes", "version bump", "release notes describe"):
            self.assertNotIn(gone, text)

    def test_release_check_browser_lines_follow_h5(self):
        h5 = questions()["H5"]["options"]
        before_release = self.skill("release-check", H5=h5[3])
        self.assertIn("Browser check before release", before_release)
        self.assertNotIn("Browser check before release", self.skill("release-check", H5=h5[0]))
        dod = [line for line in self.skill("release-check", H5=h5[0]).splitlines() if H11_TEXT in line]
        self.assertEqual(len(dod), 1)
        self.assertNotIn("does not apply", dod[0])
        for answer in ("No", None):
            with self.subTest(H5=answer):
                dod = [line for line in self.skill("release-check", H5=answer).splitlines() if H11_TEXT in line]
                self.assertEqual(len(dod), 1)
                self.assertIn("browser check part does not apply", dod[0])

    def test_requirements_lifecycle_prints_m6(self):
        m6 = questions()["M6"]["options"][0]
        self.assertIn(m6, self.skill("requirements-lifecycle"))
        self.assertNotIn(m6, self.skill("requirements-lifecycle", M6=None))

    def test_requirements_lifecycle_follows_a6(self):
        folders = self.skill("requirements-lifecycle", A6=A6_FOLDERS)
        self.assertIn("in-progress/", folders)
        self.assertNotIn("REQUIREMENTS.md", folders)
        self.assertIn("in-progress/", self.skill("requirements-lifecycle", A6=None))  # unanswered: the folders
        one_file = self.skill("requirements-lifecycle", A6=A6_FILE)
        self.assertIn("docs/REQUIREMENTS.md", one_file)
        self.assertNotIn("in-progress/", one_file)
        tracker = self.skill("requirements-lifecycle", A6=A6_TRACKER)
        self.assertIn(A6_TRACKER, tracker)
        self.assertNotIn("REQUIREMENTS.md", tracker)
        self.assertNotIn("in-progress/", tracker)
        for name in ("build-feature", "release-check", "project-conventions"):
            for a6 in (A6_FILE, A6_TRACKER):
                with self.subTest(skill=name, A6=a6):
                    self.assertNotIn("in-progress/", self.skill(name, A6=a6))
                    self.assertNotIn("completed/", self.skill(name, A6=a6))

    def test_new_adr_with_wiki_only_writes_in_the_wiki(self):
        wiki = self.skill("new-adr", I6="Confluence / Notion")
        self.assertIn("wiki", wiki)
        self.assertNotIn("`docs/adr/", wiki)
        self.assertIn("`docs/adr/", self.skill("new-adr", I6="ADRs in repo (docs/adr)"))

    # ---- fix round 2: pressure-test loopholes

    def test_build_feature_user_cannot_waive_a_step(self):
        track = section(self.skill("build-feature"), "## Track", "## Steps")
        self.assertIn("A user telling you to skip a step shortens it to the lite note; it does not remove it.", track)
        self.assertIn("Their request is not approval of a spec: show the spec and get a yes.", track)

    def test_impact_check_list_comes_first_and_grep_covers_the_old_name(self):
        text = self.skill("impact-check")
        self.assertIn("a list written after the diff is a description, not a check", text)
        self.assertIn("the old symbol name as plain text (patch targets, docs, comments, runbooks)", text)

    def test_db_migration_never_falls_back_to_a_hand_run_alter(self):
        self.assertIn("never fall back to a hand-run ALTER", self.skill("db-migration"))

    def test_release_check_smoke_test_waivers_and_quotes(self):
        text = self.skill("release-check")
        self.assertIn("record it in the release PR within the hour; every other line is ticked before the deploy", text)
        self.assertIn("Only a recorded decision from the tech lead waives a line; say which line was waived.", text)
        for quote in ('"it\'s not a release"', '"review is approved"'):
            self.assertIn(quote, text)
        self.assertIn("is marked completed", text)
        prod = self.skill("release-check", N4=MERGE_DEPLOYS_PROD)
        self.assertIn("record it in the merged PR", prod)
        self.assertNotIn("in the release PR within the hour", prod)
        self.assertIn("is marked completed in this PR (`requirements-lifecycle`): here this PR is the release.", prod)
        self.assertNotIn("right after the merge", prod)

    def test_requirements_lifecycle_estimate_and_criteria_rules(self):
        for a6 in (A6_FOLDERS, A6_FILE, A6_TRACKER):
            with self.subTest(A6=a6):
                text = self.skill("requirements-lifecycle", A6=a6)
                self.assertIn("The estimate comes from the person who owns the estimate, never from you", text)
                self.assertIn("a user's go-ahead is not a revised estimate", text)
                self.assertIn("cannot be `completed`; write them first", text)
                self.assertIn(
                    "Add no requirement entry (row, file or issue) and no code for the change until the revised estimate is agreed.", text
                )

    def test_new_adr_named_technology_swaps_need_an_adr(self):
        text = self.skill("new-adr")
        self.assertIn("swapping out a technology, store or mechanism named in an ADR", text)
        self.assertIn("however few lines it touches", text)
        self.assertIn("The user saying 'no need to write it up' does not waive this.", text)

    def test_project_conventions_never_weakens_a_test(self):
        text = self.skill("project-conventions")
        self.assertIn("Never skip, xfail, quarantine, retry, delete or loosen a test to get green.", text)
        self.assertIn("a late merge is acceptable", text)

    def test_definition_of_done_browser_wording_follows_h5(self):
        from render import render

        h5 = questions()["H5"]["options"]
        files = ["templates/common/CLAUDE.md.tmpl", "templates/common/.github/pull_request_template.md.tmpl"]
        for answer in h5[1:4]:
            for f in files:
                with self.subTest(H5=answer, file=f):
                    out = render((ROOT / f).read_text(), self.profile(H5=answer), name=f)
                    self.assertIn(f"the browser check is done at the point H5 sets ({answer}), not per feature", out)
            self.assertIn("not per feature", self.skill("release-check", H5=answer))
        for f in files:
            out = render((ROOT / f).read_text(), self.profile(H5=h5[0]), name=f)
            self.assertNotIn("not per feature", out)


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class RequirementsLayoutTest(unittest.TestCase):
    """docs/requirements and docs/REQUIREMENTS.md follow A6; the workspace requirements are still copied once."""

    setUp = RealTemplatesTest.setUp
    run_gen = RealTemplatesTest.run_gen
    edit = RealTemplatesTest.edit

    def gen(self, a6):
        self.edit(lambda d: d["answers"].__setitem__("A6", {"value": a6, "source": "user"}))
        return self.run_gen()

    def api(self, rel=""):
        return self.ws / "slotwise-api" / rel

    def test_folders_option_writes_the_status_folders(self):
        self.gen(A6_FOLDERS)
        for rel in STATUS_FOLDERS:
            self.assertTrue(self.api(rel + "/.gitkeep").is_file(), rel)
        self.assertFalse(self.api("docs/REQUIREMENTS.md").exists())
        self.assertIn("todo,in-progress,completed", self.api("CLAUDE.md").read_text())

    def test_one_file_option_writes_requirements_md_and_no_folders(self):
        self.gen(A6_FILE)
        self.assertIn("| ID |", self.api("docs/REQUIREMENTS.md").read_text())
        for rel in STATUS_FOLDERS:
            self.assertFalse(self.api(rel).exists(), rel)
        for f in ("CLAUDE.md", "README.md"):
            self.assertIn("docs/REQUIREMENTS.md", self.api(f).read_text(), f)
            self.assertNotIn("in-progress", self.api(f).read_text(), f)

    def test_tracker_option_writes_neither(self):
        self.gen(A6_TRACKER)
        self.assertFalse(self.api("docs/REQUIREMENTS.md").exists())
        for rel in STATUS_FOLDERS:
            self.assertFalse(self.api(rel).exists(), rel)
        self.assertNotIn("in-progress", self.api("README.md").read_text())

    def test_workspace_requirements_are_copied_once_with_every_a6(self):
        for a6 in (A6_FOLDERS, A6_FILE, A6_TRACKER):
            with self.subTest(A6=a6):
                shutil.rmtree(self.api(), ignore_errors=True)
                self.gen(a6)
                src = self.api("docs/requirements/source/clinic-prd.md")
                self.assertEqual(src.read_bytes(), (self.ws / "docs/requirements/source/clinic-prd.md").read_bytes())
                src.unlink()
                self.run_gen()
                self.assertFalse(src.exists(), "a removed requirement is not brought back")

    def test_requirements_table_survives_a_rerun(self):
        self.gen(A6_FILE)
        path = self.api("docs/REQUIREMENTS.md")
        rows = "| ID | Requirement | Status | Spec / PR |\n|---|---|---|---|\n| R1 | Book a slot | in-progress | |\n"
        path.write_text(path.read_text().replace("-->\n<!-- /buildstrata:prose -->", "-->\n" + rows + "<!-- /buildstrata:prose -->"))
        report = self.run_gen()
        self.assertIn("| R1 | Book a slot | in-progress |", path.read_text())
        self.assertNotIn("docs/REQUIREMENTS.md", report["repos"][0]["kept"])
