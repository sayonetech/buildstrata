"""Tests for stackpack.py: the plan, and running a pack's generator only after consent. All offline."""

import contextlib
import datetime
import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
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
SCRIPT = SCRIPTS / "stackpack.py"
sys.path.insert(0, str(SCRIPTS))

import generate  # noqa: E402
import stackpack  # noqa: E402
from stacks import fit_backend  # noqa: E402

MARKER = ".buildstrata/stack.json"


def entries(base: Path) -> set:
    """Every file and folder, so a leftover empty folder shows."""
    return {p.relative_to(base).as_posix() for p in base.rglob("*") if ".git" not in p.relative_to(base).parts}


def gone(pid: int) -> bool:
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return True
        time.sleep(0.05)
    os.kill(pid, signal.SIGKILL)  # do not leave it behind
    return False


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
        fit_backend(data["answers"], "Django")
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

    def test_the_infrastructure_starter_is_a_template_not_a_missing_part(self):
        """#152: an infra repo the Terraform starter serves was `no-pack`, which asks the no-starter question."""
        self.generate()
        self.assertEqual(self.plan()["slotwise-infra", ""]["status"], "template")
        data = yaml.safe_load(self.profile.read_text())
        data["answers"]["F1"] = {"value": "Pulumi", "source": "user"}
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        self.assertEqual(self.plan()["slotwise-infra", ""]["status"], "no-pack")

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

    def test_existing_go_mod_or_cargo_toml_is_app_exists(self):
        self.edit_pack(lambda p: p.update(create={"kind": "template"}))
        repo = self.ws / "slotwise-api"
        for name in ("go.mod", "Cargo.toml"):
            with self.subTest(name):
                shutil.rmtree(repo, ignore_errors=True)
                repo.mkdir()
                (repo / name).write_text("mine\n")  # there before the first render, which records the decision
                self.generate()
                self.assertEqual(self.plan()["slotwise-api", ""]["status"], "app-exists")

    def test_template_starter_written_by_generate_is_not_an_existing_app(self):
        self.edit_pack(lambda p: p.update(create={"kind": "template"}))
        (self.pack_dir / "files").mkdir()
        (self.pack_dir / "files" / "go.mod.tmpl").write_text("module app\n")
        repo = self.generate()
        self.assertTrue((repo / "go.mod").is_file())
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "template")
        self.generate()  # a re-run keeps it that way
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "template")
        (repo / "package.json").write_text("{}\n")  # a second app file does not make our starter someone's app
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "template")
        (repo / "go.mod").write_text("module app\n\nrequire x v1\n")  # the team's own work on the starter
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "template")

    def test_app_stays_existing_after_generate_wrote_the_other_pack_files(self):
        self.edit_pack(lambda p: p.update(create={"kind": "template", "starter": ["go.mod", "main.go"]}))
        (self.pack_dir / "files").mkdir()
        for name in ("go.mod.tmpl", ".gitignore"):
            (self.pack_dir / "files" / name).write_text("x\n")
        repo = self.ws / "slotwise-api"
        repo.mkdir()
        (repo / "go.mod").write_text("mine\n")
        self.generate()
        self.assertTrue((repo / ".gitignore").is_file())
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "app-exists")
        (repo / "go.mod").unlink()  # plan reads the record, as generate.py does
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "app-exists")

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

    def test_python_floor_is_what_uv_can_use_not_the_system_python(self):
        toolchain = yaml.safe_load((ROOT / "stack-packs" / "fastapi" / "pack.yaml").read_text())["toolchain"]
        self.assertEqual(toolchain["check"], ["uv", "python", "list"])
        fake = self.tmpdir / "uv"
        path = f"{self.tmpdir}{os.pathsep}{os.environ['PATH']}"
        listing = "cpython-{}-linux-x86_64-gnu    <download available>\ncpython-3.9.6-linux-x86_64-gnu    /usr/bin/python3\n"
        for highest, problems in (("3.13.1", 0), ("3.10.4", 1)):
            with self.subTest(highest):
                fake.write_text("#!/bin/sh\nprintf '" + listing.format(highest).replace("\n", "\\n") + "'\n")
                fake.chmod(0o755)
                with mock.patch.dict(os.environ, {"PATH": path}):
                    found = stackpack._floor_problems(toolchain)
                self.assertEqual(len(found), problems, found)
        self.assertIn("needs Python 3.11", found[0])
        with mock.patch.dict(os.environ, {"PATH": str(self.ws)}):
            self.assertIn("uv is not installed", stackpack._floor_problems(toolchain)[0])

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

    def test_seed_is_in_the_project_before_the_after_commands(self):
        """#101: the Nuxt lockfile must record the pnpm overrides from files/pnpm-workspace.yaml."""
        (self.pack_dir / "files" / "conf").mkdir(parents=True, exist_ok=True)
        (self.pack_dir / "files" / "conf" / "seed.txt").write_text("from the pack\n")
        repo = self.generate()
        (self.pack_dir / "copy.py").write_text("import shutil\nshutil.copyfile('conf/seed.txt', 'seen.txt')\n")
        self.edit_pack(lambda p: p["create"].update(seed=["conf/seed.txt"], after=[["python3", "-I", str(self.pack_dir / "copy.py")]]))
        done = self.run_repo()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((repo / "seen.txt").read_text(), "from the pack\n")

    def test_seed_that_is_not_a_pack_file_copies_nothing(self):
        repo = self.generate()
        self.edit_pack(lambda p: p["create"].update(seed=["no-such-file"]))
        before = tree(repo)
        done = self.run_repo()
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("create.seed: no-such-file", done.stderr)
        self.assertEqual(tree(repo), before)

    def test_edits_change_generated_files_before_the_copy(self):
        repo = self.generate()
        edits = [
            {"file": "src/app.py", "find": "generated", "replace": "edited"},
            {"file": "src/app.py", "find": "app.py", "replace": "app.py for Django", "when": "D2 = Django"},
            {"file": "src/app.py", "find": "edited", "replace": "never", "when": "D2 = Rails"},
            {"file": "gradlew", "find": "#!/bin/sh\n", "replace": "#!/bin/sh\nexit 0\n", "when": "pack.id = fake"},
        ]
        self.edit_pack(lambda p: p["create"].update(edits=edits))
        done = self.run_repo()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((repo / "src/app.py").read_text(), "edited src/app.py for Django\n")
        self.assertEqual((repo / "gradlew").read_text(), "#!/bin/sh\nexit 0\n")
        self.assertTrue(os.access(repo / "gradlew", os.X_OK))  # edited in place: the mode stays

    def test_an_edit_that_no_longer_fits_copies_nothing(self):
        repo = self.generate()
        before = tree(repo)
        for edit, text in (
            ({"file": "src/app.py", "find": "minSdk", "replace": "x"}, "has no 'minSdk'"),
            ({"file": "src/missing.py", "find": "a", "replace": "b"}, "no file src/missing.py"),
            # a link the generator made is never followed, wherever it points
            ({"file": "link", "find": "localhost", "replace": "x"}, "no file link"),
            ({"file": "linked_dir/app.py", "find": "generated", "replace": "x"}, "no file linked_dir/app.py"),
        ):
            with self.subTest(edit["file"]):
                self.edit_pack(lambda p, e=edit: p["create"].update(edits=[e]))
                done = self.run_repo()
                self.assertEqual(done.returncode, 1, done.stderr)
                self.assertIn(text, done.stderr)
                self.assertEqual(tree(repo), before)
                self.assertEqual(list(self.tmpdir.iterdir()), [])

    def test_ours_wins_and_drop(self):
        repo = self.generate()
        readme = (repo / "README.md").read_bytes()
        done = self.run_repo()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((repo / "README.md").read_bytes(), readme)
        self.assertEqual((repo / "src/app.py").read_text(), "generated src/app.py\n")
        absent = ("AGENTS.md", "node_modules", "app", "link", "linked_dir", ".git/hooks/pre-commit", "CLAUDE.md")
        for rel in (*absent, ".mcp.json", ".github", ".claude", "docs/.claude"):
            self.assertFalse(os.path.lexists(repo / rel), rel)
        marker = json.loads((repo / MARKER).read_text())
        self.assertEqual(set(marker), {"format", "pack", "run", "after", "copied", "dropped", "date"})
        self.assertEqual(marker["format"], 1)
        self.assertEqual(marker["pack"], "fake")
        self.assertEqual(marker["date"], datetime.date.today().isoformat())
        self.assertEqual(marker["run"][0][-1], "slotwise-api")
        self.assertEqual(marker["copied"], ["gradlew", "src/app.py"])
        folders = [".buildstrata/", ".claude/", ".git/", ".github/", "app/__pycache__/", "docs/.claude/", "node_modules/"]
        files = [".mcp.json", "AGENTS.md", "CLAUDE.md", "README.md", "docs/CLAUDE.md", "link", "linked_dir"]
        self.assertEqual(marker["dropped"], sorted(folders + files))
        self.assertTrue(os.access(repo / "gradlew", os.X_OK))
        self.assertEqual(json.loads(done.stdout), {"repo": "slotwise-api", "parts": [{"prefix": "", **marker}], "skipped": []})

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

    def test_plan_and_run_agree_on_a_symlinked_marker(self):
        repo = self.generate()
        real = self.ws / "elsewhere.json"
        real.write_text("{}")
        (repo / MARKER).symlink_to(real)
        for done in (self.cli("plan"), self.run_repo()):
            self.assertEqual(done.returncode, 2, done.stdout)
            self.assertIn("symlink", done.stderr)
        self.assertEqual(real.read_text(), "{}")

    # robustness
    def two_parts(self):
        """An apps repo whose backend and web parts both have a pack."""
        web = self.root / "stack-packs" / "fake2"
        shutil.copytree(self.pack_dir, web)
        data = yaml.safe_load((web / "pack.yaml").read_text())
        data.update(id="fake2", matches=["Next.js (React)"])
        data["create"]["run"][0][2] = str(web / "fake_gen.py")
        (web / "pack.yaml").write_text(yaml.safe_dump(data, sort_keys=False))
        stack = "Django + Next.js (React) + Flutter"
        self.generate([{"name": "slotwise", "kind": "apps", "stack": stack, "path": "slotwise"}])
        # only the mini templates write a web package.json; with it the part would count as `app-exists`
        (self.ws / "slotwise/apps/web/package.json").unlink()
        return self.ws / "slotwise", web

    def readme(self, repo):
        """(the README, whether the manifest still says it is ours)"""
        text = (repo / "README.md").read_text()
        files = json.loads((repo / generate.MANIFEST).read_text())["files"]
        return text, files["README.md"] == generate.digest(text)

    def test_the_readme_names_an_unfinished_app_until_it_is_there(self):
        """#122: one ready app, one whose toolchain is missing; then the tool is installed and bootstrap runs again."""
        repo, web = self.two_parts()
        before, _ = self.readme(repo)
        pack = web / "pack.yaml"
        good = pack.read_text()
        data = yaml.safe_load(good)
        data["toolchain"]["check"] = ["no-such-tool-xyz", "--version"]
        pack.write_text(yaml.safe_dump(data, sort_keys=False))
        done = self.run_repo("slotwise")
        self.assertEqual(done.returncode, 0, done.stderr)
        text, ours = self.readme(repo)
        self.assertTrue(ours)
        self.assertIn("## Not finished yet", text)
        self.assertIn("- `apps/web` (fake2) is not created yet: no-such-tool-xyz is not installed", text)
        self.assertIn("/buildstrata:bootstrap", text)
        self.assertNotIn("`apps/backend` (fake)", text)
        # generating again renders the README afresh, and the notice comes back while the app is missing
        generate.generate(self.profile, self.ws, self.root, FIXTURES / "templates-mini")
        (repo / "apps/web/package.json").unlink(missing_ok=True)
        done = self.cli("notice")
        self.assertEqual([u["prefix"] for u in json.loads(done.stdout)["unfinished"]], ["apps/web/"], done.stderr)
        self.assertEqual(self.readme(repo), (text, True))
        pack.write_text(good)  # the tool is installed
        done = self.run_repo("slotwise")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(self.readme(repo), (before, True))

    def test_a_readme_that_is_not_utf8_is_reported_not_a_crash(self):
        readme = self.generate() / "README.md"
        readme.write_bytes(b"caf\xe9\n")
        done = self.cli("notice")
        self.assertEqual((done.returncode, json.loads(done.stdout)["not_written"]), (0, ["slotwise-api/README.md"]), done.stderr)
        self.assertEqual(readme.read_bytes(), b"caf\xe9\n")

    def test_a_damaged_manifest_is_refused_with_what_to_do(self):
        manifest = self.generate() / ".buildstrata/manifest.json"
        for bad in (b"{", b"[]"):
            with self.subTest(bad):
                manifest.write_bytes(bad)
                done = self.cli("notice")
                self.assertEqual(done.returncode, 2, done.stderr)
                self.assertIn("is not a valid manifest", done.stderr)
                self.assertNotIn("Traceback", done.stderr)

    def test_the_notice_leaves_an_edited_readme_to_the_person(self):
        repo = self.generate()
        readme = repo / "README.md"
        readme.write_text(readme.read_text() + "\nOur own words.\n")
        edited = readme.read_text()
        out = json.loads(self.cli("notice").stdout)
        self.assertEqual(out["not_written"], ["slotwise-api/README.md"])
        self.assertEqual(readme.read_text(), edited)
        # a notice that is already there is still taken out, and their words stay
        readme.write_text(edited + "\n" + stackpack.notice_text([{"prefix": "", "pack": "fake", "missing": []}]))
        self.assertEqual(self.run_repo().returncode, 0)
        self.assertNotIn("Not finished yet", readme.read_text())
        self.assertIn("Our own words.", readme.read_text())

    def test_a_failing_second_part_keeps_the_first_then_only_it_is_pending(self):
        repo, web = self.two_parts()
        web_before = entries(repo / "apps/web")
        (web / "mode").write_text("fail")
        done = self.run_repo("slotwise")
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual([p["prefix"] for p in json.loads(done.stdout)["parts"]], ["apps/backend/"])
        self.assertTrue((repo / "apps/backend" / MARKER).is_file())
        self.assertEqual(entries(repo / "apps/web"), web_before)
        plan = self.plan()
        self.assertEqual(plan["slotwise", "apps/backend/"]["status"], "done")
        self.assertEqual(plan["slotwise", "apps/web/"]["status"], "ready")
        (web / "mode").write_text("")
        self.mode("fail")  # the done part must not run again
        done = self.run_repo("slotwise")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([p["prefix"] for p in json.loads(done.stdout)["parts"]], ["apps/web/"])
        self.assertTrue((repo / "apps/web/src/app.py").is_file())

    def in_process(self, *patches):
        """main(run) in this process, so that patches apply. Returns (exit code, stderr)."""
        argv = ["run", "--profile", str(self.profile), "--out", str(self.ws), "--root", str(self.root)]
        argv += ["--repo", "slotwise-api", "--yes"]
        with (self.tmpdir.parent / "stderr").open("w+") as err, contextlib.ExitStack() as stack:
            for patch in (mock.patch.object(tempfile, "tempdir", str(self.tmpdir)), *patches):
                stack.enter_context(patch)
            stack.enter_context(contextlib.redirect_stderr(err))  # a real file: the generator writes to it too
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            code = stackpack.main(argv)
            err.seek(0)
            return code, err.read()

    def test_timeout_kills_the_grandchild_too(self):
        repo = self.generate()
        before = entries(repo)
        self.mode("hang")
        code, err = self.in_process(mock.patch.object(stackpack, "TIMEOUT", 3))
        self.assertEqual(code, 1, err)
        self.assertIn("did not finish", err)
        self.assertTrue(gone(int((self.pack_dir / "pid").read_text())), "the grandchild is still running")
        self.assertEqual(list(self.tmpdir.iterdir()), [])
        self.assertEqual(entries(repo), before)

    def test_a_child_left_behind_is_killed(self):
        repo = self.generate()
        self.mode("linger")
        done = self.run_repo()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(gone(int((self.pack_dir / "pid").read_text())), "the child is still running")
        self.assertTrue((repo / "src/app.py").is_file())

    def test_sigterm_kills_the_generator(self):
        self.signalled(signal.SIGTERM)

    @unittest.skipUnless(hasattr(signal, "SIGHUP"), "no SIGHUP on this platform")
    def test_sighup_kills_the_generator(self):
        self.signalled(signal.SIGHUP)

    def signalled(self, sig):
        self.generate()
        self.mode("hang")
        argv = [sys.executable, "-I", str(SCRIPT), "run", "--profile", str(self.profile), "--out", str(self.ws)]
        argv += ["--root", str(self.root), "--repo", "slotwise-api", "--yes"]
        env = {**os.environ, "TMPDIR": str(self.tmpdir)}
        proc = subprocess.Popen(argv, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(proc.kill)
        pid_file = self.pack_dir / "pid"
        for _ in range(200):
            if pid_file.is_file():
                break
            time.sleep(0.05)
        proc.send_signal(sig)
        self.assertEqual(proc.wait(timeout=20), 128 + sig)  # through the clean-up, not killed by the signal
        self.assertTrue(gone(int(pid_file.read_text())), "the grandchild is still running")
        self.assertEqual(list(self.tmpdir.iterdir()), [])

    def test_a_failed_copy_is_rolled_back(self):
        repo = self.generate()
        before, contents = entries(repo), tree(repo)
        real = stackpack._write
        for failing in ("app.py", "stack.json"):  # mid-copy, and the marker after every file is in
            for error in (OSError, ValueError):
                with self.subTest(failing=failing, error=error):

                    def write(path, data, mode, failing=failing, error=error):
                        if path.name == failing:
                            raise error("disk trouble")
                        real(path, data, mode)

                    code, err = self.in_process(mock.patch.object(stackpack, "_write", write))
                    self.assertEqual(code, 1, err)
                    self.assertIn("disk trouble", err)
                    self.assertEqual(entries(repo), before)
                    self.assertEqual(tree(repo), contents)

    def test_project_swapped_for_a_symlink_by_an_after_command(self):
        repo = self.generate()
        before = entries(repo)
        swap = self.pack_dir / "swap.py"
        swap.write_text(
            "import os\nhere = os.getcwd()\nos.chdir('..')\nos.rename(here, here + '.moved')\nos.symlink(here + '.moved', here)\n"
        )
        self.edit_pack(lambda p: p["create"].update(after=[["python3", "-I", str(swap)]]))
        done = self.run_repo()
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertEqual(entries(repo), before)

    def test_built_in_drop_list_needs_no_pack_entry(self):
        for rel in (
            "AGENTS.md",
            "CLAUDE.md",
            ".husky/pre-commit",
            "apps/x/.husky/_/husky.sh",
            ".pnpmfile.cjs",
            "sub/.pnpmfile.mjs",
            "claude.md",
            ".mcp.json",
            ".github/a",
            "a/.claude/b",
            ".buildstrata/stack.json",
            "docs/CLAUDE.md",
            "a/b/agents.md",
            "a/.mcp.json",
        ):
            self.assertTrue(stackpack.dropped_by(rel, []), rel)
        for rel in ("docs/CLAUDE.md.bak", "src/app.py", "github/a"):
            self.assertFalse(stackpack.dropped_by(rel, []), rel)

    def test_an_app_that_is_already_there_is_never_run(self):
        repo = self.generate()
        for name in ("pyproject.toml", "package.json"):
            with self.subTest(name):
                (repo / name).write_text("made by hand\n")
                before = tree(repo)
                self.assertEqual(self.plan()["slotwise-api", ""]["status"], "app-exists")
                self.mode("fail")  # it must not even start
                done = self.run_repo()
                self.assertEqual(done.returncode, 3, done.stderr)
                self.assertIn(name, done.stderr)
                self.assertEqual(tree(repo), before)
                (repo / name).unlink()

    def test_an_existing_app_in_one_part_leaves_the_other_pending(self):
        repo, _ = self.two_parts()
        (repo / "apps/backend/pyproject.toml").write_text("made by hand\n")
        plan = self.plan()
        self.assertEqual(plan["slotwise", "apps/backend/"]["status"], "app-exists")
        self.assertEqual(plan["slotwise", "apps/web/"]["status"], "ready")
        self.mode("fail")
        done = self.run_repo("slotwise")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual([p["prefix"] for p in json.loads(done.stdout)["parts"]], ["apps/web/"])
        self.assertFalse((repo / "apps/backend" / MARKER).exists())

    def fake_script(self, name, body):
        """A stand-in command beside the fake pack. Returns its argv."""
        script = self.pack_dir / name
        script.write_text(body)
        return ["python3", "-I", str(script)]

    def test_cwd_project_runs_inside_named_folder(self):
        repo = self.generate()
        # marker.txt says where the command ran and what was in there when it started
        body = "import os\nfound = os.listdir()\nopen('marker.txt', 'w').write(f'{os.path.basename(os.getcwd())} {found}')\n"
        argv = self.fake_script("here.py", body) + ["fake-gen==1.0"]
        self.edit_pack(lambda p: p["create"].update(cwd="project", run=[argv]))
        done = self.run_repo()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual((repo / "marker.txt").read_text(), "slotwise-api []")
        self.assertTrue((repo / MARKER).is_file())

    def test_existing_gemfile_pom_gradle_or_manage_py_is_app_exists(self):
        repo = self.generate()
        for name in ("Gemfile", "pom.xml", "build.gradle", "build.gradle.kts", "manage.py"):
            with self.subTest(name):
                (repo / name).write_text("made by hand\n")
                before = entries(repo)
                self.assertEqual(self.plan()["slotwise-api", ""]["status"], "app-exists")
                self.mode("fail")  # it must not even start
                done = self.run_repo()
                self.assertEqual(done.returncode, 3, done.stderr)
                self.assertIn(name, done.stderr)
                self.assertEqual(entries(repo), before)
                (repo / name).unlink()

    def test_java_version_on_stderr_is_read(self):
        self.generate()
        # `java -version` prints to stderr, after a line about JAVA_TOOL_OPTIONS when that is set
        body = """import sys
print('Picked up JAVA_TOOL_OPTIONS: -Dhttp.proxyHost=10.0.0.1', file=sys.stderr)
print('openjdk version "17.0.9"', file=sys.stderr)
"""
        check = self.fake_script("java.py", body)
        self.edit_pack(lambda p: p["toolchain"].update(name="java-maven", check=check, floor=["21"]))
        entry = self.plan()["slotwise-api", ""]
        self.assertEqual(entry["status"], "toolchain-missing")
        self.assertIn("17.0.9", entry["missing"][0])
        self.edit_pack(lambda p: p["toolchain"].update(floor=["17"]))
        self.assertEqual(self.plan()["slotwise-api", ""]["status"], "ready")

    def test_a_java_version_without_a_dot_is_read(self):
        self.generate()
        # a JDK's first release of a feature version prints no dotted number; an update release does
        cases = (
            ("25", 'openjdk version "25" 2025-09-16\nOpenJDK Runtime Environment (build 25+36)'),
            ("25.0.1", 'openjdk version "25.0.1" 2025-10-21\nOpenJDK Runtime Environment (build 25.0.1+8)'),
        )
        for version, output in cases:
            with self.subTest(version):
                body = f"import sys\nprint({output!r}, file=sys.stderr)\n"
                check = self.fake_script("java.py", body)
                self.edit_pack(lambda p, argv=check: p["toolchain"].update(name="java-maven", check=argv, floor=["25"]))
                entry = self.plan()["slotwise-api", ""]
                self.assertEqual((entry["status"], entry["missing"]), ("ready", []))
                self.edit_pack(lambda p: p["toolchain"].update(floor=["26"]))
                self.assertIn(f"found {version};", self.plan()["slotwise-api", ""]["missing"][0])

    def test_a_program_an_earlier_step_installs_is_not_required_up_front(self):
        self.generate()
        # Rails: `gem install --install-dir .gemhome ...`, then `env ... .gemhome/bin/rails new ...`
        later = ["env", "GEM_HOME=.gemhome", ".gemhome/bin/demo", "demo==1.0", "{name}"]
        self.edit_pack(lambda p: p["create"]["run"].append(later))
        entry = self.plan()["slotwise-api", ""]
        self.assertEqual((entry["status"], entry["missing"]), ("ready", []))

    def test_failed_download_leaves_repo_untouched(self):
        repo = self.generate()
        before = tree(repo)
        body = "open('starter.zip', 'w').write('half')\nraise SystemExit(22)\n"  # curl -f on an HTTP error
        argv = self.fake_script("download.py", body) + ["fake-gen==1.0"]
        self.edit_pack(lambda p: p["create"].update(run=[argv]))
        done = self.run_repo()
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("download.py", done.stderr)
        self.assertIn("exit code 22", done.stderr)
        self.assertEqual(tree(repo), before)
        self.assertEqual(list(self.tmpdir.iterdir()), [])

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

    def test_plan_takes_a_ready_draft_only_with_draft(self):
        data = yaml.safe_load(self.profile.read_text())
        data["status"] = "draft"
        self.profile.write_text(yaml.safe_dump(data, sort_keys=False))
        refused = self.cli("plan")
        self.assertEqual(refused.returncode, 2, refused.stderr)
        self.assertIn("status", refused.stderr)
        done = self.cli("plan", "--draft")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertTrue(json.loads(done.stdout)["repos"])
        self.assertEqual(list(self.tmpdir.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
