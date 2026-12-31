"""Tests for skills/api-contract/scripts/contract_check.py (ADR 0052)."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# A git hook exports GIT_DIR and more; the git calls here must not act on the repo the hook runs in (#42).
# tests/run.sh clears them too; this covers the file run on its own. GIT_EXEC_PATH is kept.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "api-contract" / "scripts" / "contract_check.py"
sys.path.insert(0, str(SCRIPT.parent))

from contract_check import check_owner, fetch, verify  # noqa: E402

SPEC = """# Cancel a booking: design

Requirement: R4

Touches: UI, API

Consumers: slotwise-web, slotwise-mobile

## Acceptance criteria

AC-1: WHEN a member cancels a booking THE SYSTEM SHALL mark it cancelled.
"""

CONTRACT = """openapi: 3.1.0
info:
  title: Slotwise API
  version: 1.3.0
paths:
  /v1/bookings/{id}/cancel:
    post:
      responses:
        '204':
          description: Cancelled
"""

CHANGELOG = """# API changelog

## 1.3.0 (2026-12-31)

- Added `POST /v1/bookings/{id}/cancel`.

## 1.2.0 (2026-11-02)

- Added `GET /v1/bookings`.
"""


def replace(text, old, new):
    assert old in text, old
    return text.replace(old, new)


class Owner(unittest.TestCase):
    def test_a_sound_handoff_passes(self):
        got = check_owner(SPEC, CONTRACT, CHANGELOG)
        self.assertTrue(got["ok"], got["problems"])
        self.assertEqual(got["version"], "1.3.0")
        self.assertEqual(got["consumers"], ["slotwise-web", "slotwise-mobile"])

    def test_a_spec_that_does_not_touch_api_is_a_problem(self):
        got = check_owner(replace(SPEC, "Touches: UI, API", "Touches: UI"), CONTRACT, CHANGELOG)
        self.assertFalse(got["ok"])
        self.assertTrue(any("Touches" in p for p in got["problems"]))

    def test_no_consumers_line_is_a_problem(self):
        got = check_owner(replace(SPEC, "Consumers: slotwise-web, slotwise-mobile\n", ""), CONTRACT, CHANGELOG)
        self.assertFalse(got["ok"])
        self.assertTrue(any("Consumers" in p for p in got["problems"]))

    def test_an_empty_consumers_line_is_a_problem(self):
        got = check_owner(replace(SPEC, "Consumers: slotwise-web, slotwise-mobile", "Consumers:"), CONTRACT, CHANGELOG)
        self.assertFalse(got["ok"])

    def test_openapi_30_is_a_problem(self):
        got = check_owner(SPEC, replace(CONTRACT, "openapi: 3.1.0", "openapi: 3.0.3"), CHANGELOG)
        self.assertFalse(got["ok"])
        self.assertTrue(any("3.1" in p for p in got["problems"]))

    def test_a_version_that_is_not_semver_is_a_problem(self):
        got = check_owner(SPEC, replace(CONTRACT, "version: 1.3.0", "version: v1"), CHANGELOG)
        self.assertFalse(got["ok"])
        self.assertTrue(any("semver" in p for p in got["problems"]))

    def test_quoted_version_is_read(self):
        got = check_owner(SPEC, replace(CONTRACT, "version: 1.3.0", "version: '1.3.0'"), CHANGELOG)
        self.assertTrue(got["ok"], got["problems"])

    def test_no_changelog_entry_for_the_version_is_a_problem(self):
        got = check_owner(SPEC, replace(CONTRACT, "version: 1.3.0", "version: 1.4.0"), CHANGELOG)
        self.assertFalse(got["ok"])
        self.assertTrue(any("changelog" in p.lower() for p in got["problems"]))

    def test_a_version_only_in_prose_is_not_an_entry(self):
        log = "# API changelog\n\nWe will release 1.3.0 soon.\n"
        self.assertFalse(check_owner(SPEC, CONTRACT, log)["ok"])

    def test_an_empty_entry_is_a_problem(self):
        log = "# API changelog\n\n## 1.3.0 (2026-12-31)\n\n## 1.2.0\n\n- x\n"
        self.assertFalse(check_owner(SPEC, CONTRACT, log)["ok"])

    def test_a_version_under_a_nested_key_is_not_info_version(self):
        contract = "openapi: 3.1.0\ninfo:\n  title: X\n  contact:\n    version: 9.9.9\n  version: 1.3.0\npaths: {}\n"
        self.assertEqual(check_owner(SPEC, contract, CHANGELOG)["version"], "1.3.0")


def git(cwd, *args):
    cmd = ["git", "-c", "user.email=nobody", "-c", "user.name=test", *args]
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


class Repos:
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.owner = self.tmp / "slotwise-api"
        self.owner.mkdir()
        git(self.owner, "init", "-q")
        (self.owner / "openapi.yaml").write_text(CONTRACT)
        git(self.owner, "add", ".")
        git(self.owner, "commit", "-q", "-m", "contract 1.3.0")
        git(self.owner, "tag", "api-v1.3.0")
        self.consumer = self.tmp / "slotwise-web"
        self.consumer.mkdir()


class Lock(Repos, unittest.TestCase):
    def test_fetch_writes_the_copy_and_its_lock(self):
        entry = fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        copy = self.consumer / "contracts" / "slotwise-api" / "openapi.yaml"
        self.assertEqual(copy.read_text(), CONTRACT)
        lock = json.loads((self.consumer / "contracts" / "lock.json").read_text())
        self.assertEqual(lock["slotwise-api"], entry)
        self.assertEqual(entry["tag"], "api-v1.3.0")
        self.assertEqual(entry["commit"], git(self.owner, "rev-parse", "api-v1.3.0"))
        self.assertEqual(entry["sha256"], hashlib.sha256(CONTRACT.encode()).hexdigest())

    def test_verify_passes_on_an_untouched_copy(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        got = verify(self.consumer)
        self.assertTrue(got["ok"], got["problems"])

    def test_verify_fails_on_an_edited_copy(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        copy = self.consumer / "contracts" / "slotwise-api" / "openapi.yaml"
        copy.write_text(CONTRACT + "# local edit\n")
        got = verify(self.consumer)
        self.assertFalse(got["ok"])
        self.assertTrue(any("slotwise-api" in p for p in got["problems"]))

    def test_verify_fails_on_a_missing_copy(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        (self.consumer / "contracts" / "slotwise-api" / "openapi.yaml").unlink()
        self.assertFalse(verify(self.consumer)["ok"])

    def test_verify_with_no_lock_is_ok_and_says_so(self):
        got = verify(self.consumer)
        self.assertTrue(got["ok"])
        self.assertEqual(got["contracts"], [])

    def test_fetch_of_a_missing_tag_raises(self):
        with self.assertRaises(RuntimeError):
            fetch(self.consumer, "slotwise-api", str(self.owner), "api-v9.9.9")

    def test_an_owner_name_with_a_path_is_refused(self):
        with self.assertRaises(ValueError):
            fetch(self.consumer, "../evil", str(self.owner), "api-v1.3.0")

    def test_a_repo_or_tag_that_looks_like_an_option_is_refused(self):
        with self.assertRaises(ValueError):
            fetch(self.consumer, "slotwise-api", "--upload-pack=touch /tmp/x", "api-v1.3.0")
        with self.assertRaises(ValueError):
            fetch(self.consumer, "slotwise-api", str(self.owner), "--help")

    def test_a_second_fetch_updates_only_that_entry(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        lock = self.consumer / "contracts" / "lock.json"
        data = json.loads(lock.read_text())
        data["other-api"] = {"repo": "x", "tag": "t", "commit": "c", "sha256": "s", "path": "contracts/other-api/openapi.yaml"}
        lock.write_text(json.dumps(data))
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        self.assertIn("other-api", json.loads(lock.read_text()))


class OwnerReview(unittest.TestCase):
    """skill-reviewer findings on the owner check (2026-12-31)."""

    def test_touches_forms_spec_check_accepts_pass(self):
        for line in ("Touches: UI, API.", "- Touches: API", "**Touches:** UI, api"):
            with self.subTest(line=line):
                got = check_owner(replace(SPEC, "Touches: UI, API", line), CONTRACT, CHANGELOG)
                self.assertTrue(got["ok"], got["problems"])

    def test_consumers_as_bold_or_a_list(self):
        bold = replace(SPEC, "Consumers: slotwise-web", "**Consumers:** slotwise-web")
        self.assertTrue(check_owner(bold, CONTRACT, CHANGELOG)["ok"])
        listed = replace(SPEC, "Consumers: slotwise-web, slotwise-mobile", "Consumers:\n\n- slotwise-web\n- slotwise-mobile")
        got = check_owner(listed, CONTRACT, CHANGELOG)
        self.assertEqual(got["consumers"], ["slotwise-web", "slotwise-mobile"], got["problems"])

    def test_placeholder_consumers_do_not_count(self):
        for value in ("none", "TBD", "n/a"):
            with self.subTest(value=value):
                spec = replace(SPEC, "slotwise-web, slotwise-mobile", value)
                self.assertFalse(check_owner(spec, CONTRACT, CHANGELOG)["ok"])

    def test_a_keep_a_changelog_subsection_is_an_entry(self):
        log = "# API changelog\n\n## 1.3.0 (2026-12-31)\n\n### Added\n\n- `POST /v1/bookings/{id}/cancel`\n"
        self.assertTrue(check_owner(SPEC, CONTRACT, log)["ok"])

    def test_the_version_must_move_past_the_previous_one(self):
        self.assertTrue(check_owner(SPEC, CONTRACT, CHANGELOG, previous="1.2.0")["ok"])
        for prev in ("1.3.0", "1.4.0"):
            with self.subTest(previous=prev):
                got = check_owner(SPEC, CONTRACT, CHANGELOG, previous=prev)
                self.assertFalse(got["ok"])
                self.assertTrue(any("higher" in p for p in got["problems"]), got["problems"])

    def test_openapi_3_10_is_not_3_1(self):
        self.assertFalse(check_owner(SPEC, replace(CONTRACT, "3.1.0", "3.10.0"), CHANGELOG)["ok"])

    def test_info_with_a_comment_is_read(self):
        got = check_owner(SPEC, replace(CONTRACT, "info:\n", "info:  # metadata\n"), CHANGELOG)
        self.assertEqual(got["version"], "1.3.0", got["problems"])

    def test_a_json_contract_says_unsupported(self):
        got = check_owner(SPEC, '{"openapi": "3.1.0", "info": {"version": "1.3.0"}}', CHANGELOG)
        self.assertFalse(got["ok"])
        self.assertTrue(any("YAML" in p for p in got["problems"]), got["problems"])


class LockReview(Repos, unittest.TestCase):
    """skill-reviewer findings on fetch and verify (2026-12-31)."""

    def lock(self):
        return self.consumer / "contracts" / "lock.json"

    def test_verify_ignores_the_path_in_the_lock(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        decoy = self.consumer / "decoy.yaml"
        decoy.write_text(CONTRACT)
        data = json.loads(self.lock().read_text())
        data["slotwise-api"]["path"] = str(decoy)
        self.lock().write_text(json.dumps(data))
        (self.consumer / "contracts" / "slotwise-api" / "openapi.yaml").write_text("edited\n")
        self.assertFalse(verify(self.consumer)["ok"])

    def test_a_copy_with_no_lock_entry_fails(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        self.lock().write_text("{}")
        self.assertFalse(verify(self.consumer)["ok"])
        self.lock().unlink()
        self.assertFalse(verify(self.consumer)["ok"])

    def test_a_badly_shaped_lock_raises(self):
        (self.consumer / "contracts").mkdir()
        for text in ("[]", '{"slotwise-api": "x"}', '{"../x": {"sha256": "a"}}', '{"a\\nb": {"sha256": "a"}}'):
            with self.subTest(lock=text):
                self.lock().write_text(text)
                with self.assertRaises(ValueError):
                    verify(self.consumer)

    def test_a_symlinked_copy_fails(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        copy = self.consumer / "contracts" / "slotwise-api" / "openapi.yaml"
        real = self.consumer / "real.yaml"
        real.write_bytes(copy.read_bytes())
        copy.unlink()
        copy.symlink_to(real)
        self.assertFalse(verify(self.consumer)["ok"])

    def test_fetch_refuses_credentials_and_remote_helpers(self):
        for repo in (
            "https://user:secret@example.org/api.git",
            "foo::bar",
            "ext::sh -c x",
            "http://example.org/a.git",
            "git://example.org/a.git",
        ):
            with self.subTest(repo=repo):
                with self.assertRaises(ValueError):
                    fetch(self.consumer, "slotwise-api", repo, "api-v1.3.0")

    def test_fetch_takes_a_relative_local_path(self):
        cwd = os.getcwd()
        os.chdir(self.tmp)
        try:
            entry = fetch(self.consumer, "slotwise-api", "slotwise-api", "api-v1.3.0")
        finally:
            os.chdir(cwd)
        self.assertEqual(entry["tag"], "api-v1.3.0")

    def test_fetch_refuses_a_directory_or_symlink_path(self):
        (self.owner / "spec").mkdir()
        (self.owner / "spec" / "a.yaml").write_text(CONTRACT)
        (self.owner / "link.yaml").symlink_to("openapi.yaml")
        git(self.owner, "add", ".")
        git(self.owner, "commit", "-q", "-m", "more")
        git(self.owner, "tag", "api-v1.3.1")
        for path in ("spec", "link.yaml"):
            with self.subTest(path=path):
                with self.assertRaises(RuntimeError):
                    fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.1", path=path)

    def test_a_moved_tag_is_refused(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        (self.owner / "openapi.yaml").write_text(CONTRACT + "# moved\n")
        git(self.owner, "commit", "-q", "-am", "moved")
        git(self.owner, "tag", "-f", "api-v1.3.0")
        with self.assertRaises(RuntimeError):
            fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")

    def test_fetch_keeps_copies_byte_for_byte(self):
        fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        self.assertEqual((self.consumer / "contracts" / ".gitattributes").read_text(), "* -text\n")

    def test_an_owner_name_with_a_newline_is_refused(self):
        with self.assertRaises(ValueError):
            fetch(self.consumer, "abc\n", str(self.owner), "api-v1.3.0")


class PrReview(Repos, unittest.TestCase):
    """PR #181 review findings (2026-12-31)."""

    def test_previous_takes_the_tag_name(self):
        self.assertTrue(check_owner(SPEC, CONTRACT, CHANGELOG, previous="api-v1.2.0")["ok"])
        self.assertFalse(check_owner(SPEC, CONTRACT, CHANGELOG, previous="api-v1.3.0")["ok"])

    def test_a_lock_with_a_non_string_commit_raises(self):
        (self.consumer / "contracts").mkdir()
        (self.consumer / "contracts" / "lock.json").write_text('{"slotwise-api": {"sha256": "a", "commit": 5}}')
        with self.assertRaises(ValueError):
            verify(self.consumer)

    def test_fetch_refuses_a_symlinked_gitattributes(self):
        (self.consumer / "contracts").mkdir()
        target = self.tmp / "elsewhere"
        target.write_text("keep\n")
        (self.consumer / "contracts" / ".gitattributes").symlink_to(target)
        with self.assertRaises(ValueError):
            fetch(self.consumer, "slotwise-api", str(self.owner), "api-v1.3.0")
        self.assertEqual(target.read_text(), "keep\n")


class Cli(unittest.TestCase):
    def run_cli(self, *args, cwd=None):
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], capture_output=True, text=True, cwd=cwd)

    def test_owner_exit_codes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "spec.md").write_text(SPEC)
            (root / "openapi.yaml").write_text(CONTRACT)
            (root / "CHANGELOG-api.md").write_text(CHANGELOG)
            args = ("owner", "--spec", "spec.md", "--contract", "openapi.yaml", "--changelog", "CHANGELOG-api.md")
            r = self.run_cli(*args, cwd=root)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            (root / "CHANGELOG-api.md").write_text("# API changelog\n")
            r = self.run_cli(*args, cwd=root)
            self.assertEqual(r.returncode, 1)
            self.assertFalse(json.loads(r.stdout)["ok"])

    def test_bad_usage_and_missing_files_exit_2(self):
        self.assertEqual(self.run_cli().returncode, 2)
        self.assertEqual(self.run_cli("owner", "--spec", "/nonexistent", "--contract", "x", "--changelog", "y").returncode, 2)

    def test_verify_cli(self):
        with tempfile.TemporaryDirectory() as d:
            r = self.run_cli("verify", d)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
