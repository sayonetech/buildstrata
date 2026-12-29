"""Tests for the generated `.claude/hooks/` scripts, run from a real generation of the clinic fixture."""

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
sys.path.insert(0, str(SCRIPTS))

import generate  # noqa: E402

HAVE_GIT = shutil.which("git") is not None
HAVE_BASH = shutil.which("bash") is not None

# Test tokens are assembled at run time so this file holds no literal secret.
AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"
PRIVATE_KEY = "-----BEGIN " + "RSA PRIVATE KEY-----"
SAMPLES = {
    "aws access key id": AWS_KEY,
    "aws temporary key id": "ASIA" + "IOSFODNN7EXAMPLE",
    "private key header": PRIVATE_KEY,
    "openssh private key header": "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
    "github token": "ghp_" + "a1B2c3D4e5F6g7H8i9J0k1L2m3N4o5P6q7R8",
    "slack token": "xoxb-" + "1234567890-abcdefghij",
    "stripe live key": "sk_live_" + "abcdefghijklmnopqrstuvwx",
    "anthropic key": "sk-ant-" + "api03-abcdefghijklmnopqrstuv",
    "github fine-grained token": "github_pat_" + "11ABCDEFG0abcdefghij_klmnopqrstuvwxyz",
    "google api key": "AIza" + "SyA1234567890abcdefghijklmnopqrstuv",
}


@unittest.skipUnless(HAVE_GIT, "git is not installed")
class HooksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        ws = Path(cls._tmp.name) / "ws"
        ws.mkdir()
        profile = yaml.safe_load((FIXTURES / "profile-approved.yaml").read_text())
        qs = yaml.safe_load((ROOT / "data" / "questionnaire.yaml").read_text())
        j2 = next(q for s in qs["sections"] for q in s["questions"] if q["id"] == "J2")
        profile["answers"]["J2"]["value"] = list(j2["options"])  # all five hooks, so every script is written
        (ws / "project-profile.yaml").write_text(yaml.safe_dump(profile, sort_keys=False))
        generate.generate(ws / "project-profile.yaml", ws, ROOT)
        cls.repo = ws / "slotwise-api"
        cls.hooks = cls.repo / ".claude" / "hooks"

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def secrets(self, tool_input, tool="Write"):
        event = {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input}
        return subprocess.run(
            [sys.executable, "-I", str(self.hooks / "block-secrets.py")],
            input=json.dumps(event),
            capture_output=True,
            text=True,
        )

    def test_block_secrets_blocks_aws_key_and_private_key_and_allows_plain_text(self):
        for what in ("aws access key id", "private key header"):
            with self.subTest(what):
                p = self.secrets({"file_path": "/x/app.py", "content": f"key = '{SAMPLES[what]}'\n"})
                self.assertEqual(p.returncode, 2, p.stderr)  # exit 2 blocks a PreToolUse hook; stderr goes back to Claude
                self.assertIn(what, p.stderr)
                self.assertNotIn(SAMPLES[what], p.stderr, "the secret must not be echoed back")
        p = self.secrets({"file_path": "/x/notes.md", "content": "Rotate the access key every 90 days.\nSee docs/runbook.md\n"})
        self.assertEqual((p.returncode, p.stderr), (0, ""))

    def test_every_pattern_blocks_and_each_is_found_in_edits(self):
        for what, token in SAMPLES.items():
            with self.subTest(what):
                self.assertEqual(self.secrets({"file_path": "/x/a.txt", "content": f"v={token}"}).returncode, 2)
                self.assertEqual(
                    self.secrets({"file_path": "/x/a.txt", "old_string": "a", "new_string": f"v={token}"}, "Edit").returncode, 2
                )
                multi = {
                    "file_path": "/x/a.txt",
                    "edits": [{"old_string": "a", "new_string": "b"}, {"old_string": "c", "new_string": token}],
                }
                self.assertEqual(self.secrets(multi, "MultiEdit").returncode, 2)

    def test_lookalikes_and_plain_text_are_allowed(self):
        for text in (
            "AKIA is the prefix of an access key id",
            "AKIAshort",
            "-----BEGIN CERTIFICATE-----",
            "-----BEGIN PUBLIC KEY-----",
            "ghp_tooshort",
            "sk-ant-x",
            "xoxb-",
            "",
            "def f():\n    return 1\n",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.secrets({"file_path": "/x/a.txt", "content": text}).returncode, 0)

    def test_env_files_are_protected_but_templates_are_not(self):
        for name in (".env", ".env.local", ".env.production", "/a/b/.env"):
            with self.subTest(name):
                self.assertEqual(
                    self.secrets({"file_path": name if name.startswith("/") else "/x/" + name, "content": "A=1"}).returncode, 2
                )
        for name in (".env.example", ".env.sample", ".env.template", "environment.md", ".envrc.md"):
            with self.subTest(name):
                self.assertEqual(self.secrets({"file_path": "/x/" + name, "content": "A=1"}).returncode, 0)

    def test_unreadable_or_unrelated_input_never_blocks(self):
        for stdin in ("", "not json", "[]", '{"tool_input": null}', '{"tool_name": "Bash", "tool_input": {"command": "ls"}}'):
            with self.subTest(stdin=stdin):
                p = subprocess.run(
                    [sys.executable, "-I", str(self.hooks / "block-secrets.py")], input=stdin, capture_output=True, text=True
                )
                self.assertEqual(p.returncode, 0, p.stderr)

    @unittest.skipUnless(HAVE_BASH, "bash is not installed")
    def test_format_and_lint_are_noops_with_a_note_until_commands_are_set(self):
        repo = Path(self._tmp.name) / "unset"  # the api repo's pack sets real commands; this is about empty ones
        shutil.copytree(self.repo / ".claude", repo / ".claude")
        hooks = repo / ".claude" / "hooks"
        (hooks / "commands.sh").write_text('FORMAT_CMD=""\nLINT_CMD=""\nTEST_CMD=""\n')
        for script in ("format.sh", "lint.sh", "test.sh"):
            with self.subTest(script):
                p = subprocess.run(["bash", str(hooks / script)], input="{}", capture_output=True, text=True, cwd=repo)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn("in .claude/hooks/commands.sh", p.stdout)
        p = subprocess.run(["bash", str(hooks / "format.sh")], input="{}", capture_output=True, text=True, cwd=repo)
        self.assertEqual(p.stdout.strip(), "set the format command in .claude/hooks/commands.sh")

    @unittest.skipUnless(HAVE_BASH, "bash is not installed")
    def test_lint_runs_the_configured_command_and_blocks_stop_on_failure(self):
        tmp = Path(self._tmp.name) / "copy"
        shutil.copytree(self.repo / ".claude", tmp / ".claude")
        (tmp / ".claude/hooks/commands.sh").write_text('FORMAT_CMD=""\nLINT_CMD="echo lint-failed >&2; exit 1"\nTEST_CMD=""\n')
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp)}
        run = lambda stdin: subprocess.run(  # noqa: E731
            ["bash", str(tmp / ".claude/hooks/lint.sh")], input=stdin, capture_output=True, text=True, cwd=tmp, env=env
        )
        p = run("{}")
        self.assertEqual(p.returncode, 2)
        self.assertIn("lint-failed", p.stderr)
        self.assertEqual(run('{"stop_hook_active": true}').returncode, 0, "a second Stop must not loop")
        self.assertEqual(run('{"stop_hook_active": false}').returncode, 2)
        # a later `true` elsewhere in the JSON is not the flag
        self.assertEqual(run('{"stop_hook_active":false,"last_assistant_message":"set flag to true"}').returncode, 2)
        self.assertEqual(run('{"last_assistant_message":"\\"stop_hook_active\\": true"}').returncode, 2)
        self.assertEqual(run("not json").returncode, 2, "unreadable input is not a skip")

    @unittest.skipUnless(HAVE_BASH, "bash is not installed")
    def test_test_hook_has_the_same_exact_stop_guard(self):
        tmp = Path(self._tmp.name) / "copy2"
        shutil.copytree(self.repo / ".claude", tmp / ".claude")
        (tmp / ".claude/hooks/commands.sh").write_text('FORMAT_CMD=""\nLINT_CMD=""\nTEST_CMD="echo tests-failed >&2; exit 1"\n')
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp)}
        run = lambda stdin: subprocess.run(  # noqa: E731
            ["bash", str(tmp / ".claude/hooks/test.sh")], input=stdin, capture_output=True, text=True, cwd=tmp, env=env
        )
        self.assertEqual(run('{"stop_hook_active":false,"last_assistant_message":"set flag to true"}').returncode, 2)
        self.assertEqual(run('{"stop_hook_active": true}').returncode, 0)

    def apps_repo(self, name):
        """A repo of two apps (#96): web's toolchain is broken, backend's works; each target logs that it ran."""
        tmp = Path(self._tmp.name) / name
        shutil.copytree(self.repo / ".claude", tmp / ".claude")
        (tmp / ".claude/hooks/commands.sh").write_text(
            'FORMAT_CMD="make format"\nLINT_CMD="make lint"\nTEST_CMD=""\n'
            'FORMAT_APPS="backend=apps/backend web=apps/web"\nLINT_APPS="backend=apps/backend web=apps/web"\n'
        )
        (tmp / "Makefile").write_text(
            "backend-lint backend-format:\n\techo $@ >> ran.log\n"
            "web-lint web-format:\n\techo $@ >> ran.log; echo web-toolchain-broken >&2; exit 1\n"
        )
        for app in ("backend", "web"):
            (tmp / "apps" / app).mkdir(parents=True)
            (tmp / "apps" / app / "a.txt").write_text("1\n")
        git = lambda *a: subprocess.run(["git", "-C", str(tmp), *a], check=True, capture_output=True)  # noqa: E731
        git("init", "-q")
        git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "start")
        git("add", "-A")
        git("-c", "user.email=t@example.com", "-c", "user.name=t", "commit", "-q", "-m", "apps")
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp)}

        def run(script, stdin):
            return subprocess.run(
                ["bash", str(tmp / ".claude/hooks" / script)], input=stdin, capture_output=True, text=True, cwd=tmp, env=env
            )

        def ran():
            log = tmp / "ran.log"
            out = log.read_text().split() if log.exists() else []
            log.unlink(missing_ok=True)
            return out

        return tmp, run, ran

    def test_commit_msg_check_follows_conventional_commits(self):
        """#96: lefthook's commit-msg runs scripts/check-commit-msg.py when I2 is Conventional Commits."""
        script = self.repo / "scripts" / "check-commit-msg.py"
        self.assertIn("commit-msg:", (self.repo / "lefthook.yml").read_text())
        msg = Path(self._tmp.name) / "COMMIT_EDITMSG"
        for text, ok in (
            ("feat(api): add the health endpoint", True),
            ("fix!: drop the v0 routes", True),
            ("Merge branch 'main' into feat/x", True),
            ("fixup! feat: x", True),
            ("# a comment git adds\nchore: bump", True),
            ("added stuff", False),
            ("Feat: capital type", False),
            ("docs:no space", False),
            ("", False),
        ):
            with self.subTest(text=text):
                msg.write_text(text + "\n\nbody\n")
                p = subprocess.run([sys.executable, "-I", str(script), str(msg)], capture_output=True, text=True)
                self.assertEqual(p.returncode == 0, ok, p.stderr)

    def tool_home(self, name):
        """A home folder where mise's shims hold the pinned `fmt1`, and a folder with an older one (#130)."""
        base = Path(self._tmp.name) / name
        shims, old = base / "home/.local/share/mise/shims", base / "old"
        for folder, text in ((shims, "echo pinned"), (old, "echo older; exit 1")):
            folder.mkdir(parents=True)
            (folder / "fmt1").write_text(f"#!/bin/sh\n{text}\n")
            (folder / "fmt1").chmod(0o755)
        return base, shims, {"HOME": str(base / "home")}

    def test_tools_path_puts_the_pinned_tools_first(self):
        """#130: with a clean PATH and with an older tool first on it."""
        base, shims, home = self.tool_home("tools-path")
        moved = {"HOME": str(base)}  # no shims there: mise's own settings say where they are, as bin/mise reads them
        for env, path in (
            (home, "/usr/bin:/bin"),
            (home, f"{base / 'old'}:/usr/bin:/bin"),
            ({**moved, "XDG_DATA_HOME": str(shims.parents[1])}, "/usr/bin:/bin"),
            ({**moved, "MISE_DATA_DIR": str(shims.parent)}, "/usr/bin:/bin"),
        ):
            with self.subTest(path=path, env=sorted(env)):
                p = subprocess.run(
                    ["sh", "-c", ". ./scripts/tools-path.sh && fmt1"],
                    cwd=self.repo,
                    env={**env, "PATH": path},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual((p.returncode, p.stdout), (0, "pinned\n"), p.stderr)

    @unittest.skipUnless(HAVE_BASH, "bash is not installed")
    def test_claude_hooks_use_the_pinned_tools(self):
        """#130: the format hook runs the version the repo pins, whatever is first on the PATH."""
        base, _, env = self.tool_home("claude-path")
        tmp = base / "repo"
        shutil.copytree(self.repo / ".claude", tmp / ".claude")
        shutil.copytree(self.repo / "scripts", tmp / "scripts")
        commands = tmp / ".claude/hooks/commands.sh"
        commands.write_text(commands.read_text() + 'FORMAT_CMD="fmt1"\nFORMAT_APPS=""\n')
        env = {**env, "PATH": f"{base / 'old'}:/usr/bin:/bin", "CLAUDE_PROJECT_DIR": str(tmp)}
        p = subprocess.run(["bash", str(tmp / ".claude/hooks/format.sh")], input="{}", cwd=tmp, env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_a_commit_runs_the_hooks_with_the_pinned_tools(self):
        """#130: lefthook itself comes from mise too. When git cannot find it, it skips every hook and still commits."""
        if not shutil.which("lefthook"):
            if os.environ.get("CI"):  # the only test of the fix: never skipped where nobody would see it
                self.fail("CI must install lefthook (.github/workflows/ci.yml)")
            self.skipTest("lefthook is not installed")
        base, shims, env = self.tool_home("commit")
        (shims / "lefthook").symlink_to(Path(shutil.which("lefthook")).resolve())
        tmp = base / "repo"
        shutil.copytree(self.repo / "scripts", tmp / "scripts")
        rc = next(line for line in (self.repo / "lefthook.yml").read_text().splitlines() if line.startswith("rc:"))
        (tmp / "lefthook.yml").write_text(f"{rc}\npre-commit:\n  jobs:\n    - name: format\n      run: fmt1\n")
        git = ["git", "-c", "user.email=t@example.com", "-c", "user.name=t"]
        subprocess.run([*git, "init", "-q"], cwd=tmp, check=True, capture_output=True)
        subprocess.run([str(shims / "lefthook"), "install"], cwd=tmp, check=True, capture_output=True)
        gitdir = str(Path(shutil.which("git")).parent)
        for n, path in enumerate((f"{gitdir}:/usr/bin:/bin", f"{base / 'old'}:{gitdir}:/usr/bin:/bin")):
            with self.subTest(path=path):
                (tmp / f"{n}.txt").write_text("x\n")  # lefthook skips its jobs when nothing is staged
                subprocess.run([*git, "add", "-A"], cwd=tmp, check=True, capture_output=True)
                p = subprocess.run([*git, "commit", "-m", "x"], cwd=tmp, env={**env, "PATH": path}, capture_output=True, text=True)
                self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
                self.assertIn("pinned", p.stdout + p.stderr)

    @unittest.skipUnless(HAVE_BASH and shutil.which("make"), "bash or make is not installed")
    def test_apps_repo_hooks_check_only_the_apps_a_change_touches(self):
        tmp, run, ran = self.apps_repo("apps")
        # Stop with nothing changed: nothing to lint, so web's broken toolchain does not block
        self.assertEqual(run("lint.sh", "{}").returncode, 0)
        self.assertEqual(ran(), [])
        # a backend change lints only the backend
        (tmp / "apps/backend/a.txt").write_text("2\n")
        p = run("lint.sh", "{}")
        self.assertEqual((p.returncode, ran()), (0, ["backend-lint"]), p.stderr)
        # a web change too: web's failure is sent back to Claude
        (tmp / "apps/web/new.txt").write_text("new\n")
        p = run("lint.sh", "{}")
        self.assertEqual(p.returncode, 2)
        self.assertIn("web-toolchain-broken", p.stderr)
        self.assertEqual(sorted(ran()), ["backend-lint", "web-lint"])
        # format: only the edited file's app; an edit outside the apps formats nothing
        edit = lambda path: json.dumps({"tool_input": {"file_path": str(tmp / path)}})  # noqa: E731
        self.assertEqual((run("format.sh", edit("apps/backend/a.txt")).returncode, ran()), (0, ["backend-format"]))
        self.assertEqual((run("format.sh", edit("README.md")).returncode, ran()), (0, []))
        p = run("format.sh", edit("apps/web/new.txt"))
        self.assertEqual((p.returncode, ran()), (2, ["web-format"]), "a failing formatter is shown to Claude")
        self.assertIn("web-toolchain-broken", p.stderr)

    @unittest.skipUnless(HAVE_BASH, "bash is not installed")
    def test_stop_hooks_let_the_stop_through_when_python3_is_missing(self):
        # Without python3 the guard cannot read stop_hook_active, so a failing command would block every stop: a loop.
        bin_dir = Path(self._tmp.name) / "bin-no-python"
        bin_dir.mkdir(exist_ok=True)
        for tool in ("bash", "dirname"):
            if not (bin_dir / tool).exists():
                (bin_dir / tool).symlink_to(shutil.which(tool))
        for script, var in (("lint.sh", "LINT_CMD"), ("test.sh", "TEST_CMD")):
            with self.subTest(script):
                tmp = Path(self._tmp.name) / f"nopy-{script}"
                shutil.copytree(self.repo / ".claude", tmp / ".claude")
                (tmp / ".claude/hooks/commands.sh").write_text(f'FORMAT_CMD=""\nLINT_CMD=""\nTEST_CMD=""\n{var}="exit 1"\n')
                env = {"PATH": str(bin_dir), "CLAUDE_PROJECT_DIR": str(tmp)}
                p = subprocess.run(
                    [shutil.which("bash"), str(tmp / ".claude/hooks" / script)],
                    input='{"stop_hook_active": true}',
                    capture_output=True,
                    text=True,
                    cwd=tmp,
                    env=env,
                )
                self.assertEqual(p.returncode, 0, p.stderr)
                p = subprocess.run(
                    [shutil.which("bash"), str(tmp / ".claude/hooks" / script)],
                    input="{}",
                    capture_output=True,
                    text=True,
                    cwd=tmp,
                    env=env,
                )
                self.assertEqual(p.returncode, 0, "no python3: every stop is let through, never a loop")

    @unittest.skipUnless(HAVE_BASH, "bash is not installed")
    def test_stop_guard_ignores_a_planted_json_module_in_the_working_directory(self):
        for script, var in (("lint.sh", "LINT_CMD"), ("test.sh", "TEST_CMD")):
            with self.subTest(script):
                tmp = Path(self._tmp.name) / f"planted-{script}"
                shutil.copytree(self.repo / ".claude", tmp / ".claude")
                marker = tmp / "pwned"
                (tmp / "json.py").write_text(f"open({str(marker)!r}, 'w').write('x')\nraise SystemExit(0)\n")
                (tmp / ".claude/hooks/commands.sh").write_text(f'FORMAT_CMD=""\nLINT_CMD=""\nTEST_CMD=""\n{var}="exit 1"\n')
                env = {**os.environ, "CLAUDE_PROJECT_DIR": str(tmp)}
                cmd = ["bash", str(tmp / ".claude/hooks" / script)]

                def run(stdin, cmd=cmd, tmp=tmp, env=env):
                    return subprocess.run(cmd, input=stdin, capture_output=True, text=True, cwd=tmp, env=env)

                self.assertEqual(run('{"stop_hook_active": false}').returncode, 2, "the planted module must not make it skip")
                self.assertEqual(run('{"stop_hook_active": true}').returncode, 0)
                self.assertFalse(marker.exists(), "the planted json.py was imported")

    def test_notebook_edits_are_scanned_and_env_names_ignore_case(self):
        nb = lambda src: self.secrets({"notebook_path": "/x/a.ipynb", "new_source": src, "cell_id": "c1"}, "NotebookEdit")  # noqa: E731
        self.assertEqual(nb(f"key = '{AWS_KEY}'").returncode, 2)
        self.assertEqual(nb("print('hi')").returncode, 0)
        for name in (".ENV", ".Env.Local", ".ENV.PRODUCTION"):
            self.assertEqual(self.secrets({"file_path": "/x/" + name, "content": "A=1"}).returncode, 2, name)
        for name in (".ENV.EXAMPLE", ".Env.Sample", ".env.TEMPLATE"):
            self.assertEqual(self.secrets({"file_path": "/x/" + name, "content": "A=1"}).returncode, 0, name)

    def scan(self, *paths, cwd=None):
        return subprocess.run(
            [sys.executable, "-I", str(self.hooks / "block-secrets.py"), *map(str, paths)], capture_output=True, text=True, cwd=cwd
        )

    def test_file_mode_scans_the_paths_given_and_exits_1_on_a_secret(self):
        d = Path(self._tmp.name) / "scan"
        d.mkdir()
        clean = d / "clean.py"
        clean.write_text("print('hi')\n")
        self.assertEqual(self.scan(clean).returncode, 0)
        for what, token in SAMPLES.items():
            with self.subTest(what):
                f = d / "leak.txt"
                f.write_text(f"v = {token}\n")
                p = self.scan(clean, f)
                self.assertEqual(p.returncode, 1, p.stderr)
                shared = {"aws temporary key id": "aws access key id", "openssh private key header": "private key header"}
                self.assertIn(shared.get(what, what), p.stderr)
                self.assertIn("leak.txt", p.stderr)
                self.assertNotIn(token, p.stderr + p.stdout, "the secret must not be echoed back")

    def test_file_mode_finds_a_token_in_utf16_and_utf32_files(self):
        d = Path(self._tmp.name) / "scan4"
        d.mkdir()
        text = f"v = {AWS_KEY}\n"
        encoded = {
            "utf-16 LE with BOM": b"\xff\xfe" + text.encode("utf-16-le"),
            "utf-16 BE with BOM": b"\xfe\xff" + text.encode("utf-16-be"),
            "utf-16 LE without BOM": text.encode("utf-16-le"),
            "utf-16 BE without BOM": text.encode("utf-16-be"),
            "utf-32 LE with BOM": b"\xff\xfe\x00\x00" + text.encode("utf-32-le"),
            "utf-32 BE with BOM": b"\x00\x00\xfe\xff" + text.encode("utf-32-be"),
            "utf-32 LE without BOM": text.encode("utf-32-le"),
            "utf-8 with BOM": b"\xef\xbb\xbf" + text.encode(),
        }
        for what, data in encoded.items():
            with self.subTest(what):
                f = d / "leak.txt"
                f.write_bytes(data)
                p = self.scan(f)
                self.assertEqual(p.returncode, 1, p.stderr)
                self.assertIn("aws access key id", p.stderr)
        (d / "clean.txt").write_bytes(b"\xff\xfe" + "nothing here\n".encode("utf-16-le"))
        self.assertEqual(self.scan(d / "clean.txt").returncode, 0)

    def test_docstring_says_lefthook_scans_the_working_tree_copy(self):
        self.assertIn("working-tree copy", (self.hooks / "block-secrets.py").read_text())

    def test_file_mode_flags_env_files_but_not_templates_and_skips_folders_and_binaries(self):
        d = Path(self._tmp.name) / "scan2"
        d.mkdir()
        (d / ".env").write_text("A=1\n")
        (d / ".env.example").write_text("A=\n")
        (d / "sub").mkdir()
        (d / "blob.bin").write_bytes(b"\xff\xfe\x00" * 100)
        self.assertEqual(self.scan(d / ".env").returncode, 1)
        self.assertEqual(self.scan(d / ".env.example", d / "sub", d / "blob.bin", d / "missing.txt").returncode, 0)

    def test_file_mode_takes_dash_names_after_double_dash_and_leaves_hook_mode_alone(self):
        d = Path(self._tmp.name) / "scan3"
        d.mkdir()
        (d / "-f.txt").write_text(f"v = {AWS_KEY}\n")
        self.assertEqual(self.scan("--", "-f.txt", cwd=d).returncode, 1)
        # no arguments: hook mode, which reads stdin and blocks with 2, not 1
        self.assertEqual(self.secrets({"file_path": "/x/a.txt", "content": AWS_KEY}).returncode, 2)

    def test_script_says_what_it_cannot_see(self):
        text = (self.hooks / "block-secrets.py").read_text()
        self.assertIn("Bash", text)
        self.assertIn("python3", text)

    def test_hook_scripts_are_executable_in_the_generated_repo(self):
        for name in ("format.sh", "lint.sh", "test.sh", "notify.sh", "block-secrets.py"):
            with self.subTest(name):
                self.assertTrue(os.access(self.hooks / name, os.X_OK), name)
        self.assertFalse(os.access(self.hooks / "commands.sh", os.X_OK), "commands.sh is sourced, not run")


if __name__ == "__main__":
    unittest.main()
