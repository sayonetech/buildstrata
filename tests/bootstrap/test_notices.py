"""#114: every generated project carries the licence texts of the files it got from other projects, and nothing else;
our own notices list only files that exist."""

from __future__ import annotations

import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

# Run from a git hook, git exports GIT_DIR and more pointing at this repo (#42); keep GIT_EXEC_PATH, git needs it.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import generate  # noqa: E402
import notices  # noqa: E402

LISTED = re.compile(r"^- `([^`]+)`", re.M)
ADAPTED = re.compile(r"\badapted from\b", re.I)


class OurNoticesTest(unittest.TestCase):
    def test_every_listed_path_exists(self):
        for notices_file, base in (
            (ROOT / "stack-packs" / "THIRD_PARTY_NOTICES.md", ROOT / "stack-packs"),
            (ROOT / "THIRD_PARTY_NOTICES.md", ROOT),
        ):
            for rel in LISTED.findall(notices_file.read_text(encoding="utf-8")):
                with self.subTest(file=notices_file.name, path=rel):
                    self.assertTrue((base / rel).is_file())

    def test_superpowers_and_mise_have_their_licence_text(self):
        text = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
        self.assertIn("Copyright (c) 2025 Jesse Vincent", text)
        self.assertIn("Copyright (c) 2025 Jeff Dickey", text)
        self.assertIn("`templates/mise-launcher/bin/mise`", text)
        self.assertIn("`.github/PULL_REQUEST_TEMPLATE.md`", text)

    def test_notice_points_to_both_notices_files(self):
        text = (ROOT / "NOTICE").read_text(encoding="utf-8")
        self.assertIn("stack-packs/THIRD_PARTY_NOTICES.md", text)
        self.assertIn("THIRD_PARTY_NOTICES.md", text.replace("stack-packs/THIRD_PARTY_NOTICES.md", ""))

    def test_each_source_maps_to_one_section(self):
        sections = notices.load(ROOT)
        self.assertIn("stack-packs/nextjs/files/next.config.ts.tmpl", sections)
        self.assertIn("templates/mise-launcher/bin/mise", sections)
        self.assertIn("MIT License", sections["templates/mise-launcher/bin/mise"].text)


class PackFilesTest(unittest.TestCase):
    """Every pack, not only the clinic fixture's (review of #125)."""

    def test_no_pack_file_points_at_buildstrata_s_notices(self):
        for f in (ROOT / "stack-packs").rglob("*"):
            if f.is_file() and f.name != "THIRD_PARTY_NOTICES.md":
                with self.subTest(file=f.relative_to(ROOT).as_posix()):
                    self.assertNotIn("stack-packs/THIRD_PARTY_NOTICES.md", f.read_text(encoding="utf-8", errors="ignore"))

    def test_every_adapted_pack_file_has_a_section(self):
        sections = notices.load(ROOT)
        for f in (ROOT / "stack-packs").glob("*/files/**/*"):
            if not f.is_file():
                continue
            head = "\n".join(f.read_text(encoding="utf-8", errors="ignore").splitlines()[:5])
            if ADAPTED.search(head):
                with self.subTest(file=f.relative_to(ROOT).as_posix()):
                    self.assertIn(f.relative_to(ROOT).as_posix(), sections)

    def test_apache_sections_carry_the_licence_text_and_change_notes_survive(self):
        text = notices.render({".gitignore": "stack-packs/spring-boot/files/.gitignore"})
        self.assertIn("- `.gitignore` (changed: secret patterns added)", text)
        self.assertIn("TERMS AND CONDITIONS FOR USE, REPRODUCTION, AND DISTRIBUTION", text)
        self.assertNotIn("../LICENSE", text)


class GeneratedNoticesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.ws = Path(cls._tmp.name) / "ws"
        (cls.ws / "docs" / "requirements" / "source").mkdir(parents=True)
        shutil.copy(FIXTURES / "clinic-prd.md", cls.ws / "docs" / "requirements" / "source" / "clinic-prd.md")
        shutil.copy(FIXTURES / "profile-approved.yaml", cls.ws / "project-profile.yaml")
        generate.generate(cls.ws / "project-profile.yaml", cls.ws, ROOT)
        cls.repos = [p for p in cls.ws.iterdir() if (p / "project-profile.yaml").is_file()]

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    def test_every_adapted_file_is_listed_with_its_licence(self):
        self.assertTrue(self.repos)
        for repo in self.repos:
            listed = set(LISTED.findall((repo / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")))
            for f in repo.rglob("*"):
                if not f.is_file() or f.name == "THIRD_PARTY_NOTICES.md":
                    continue
                head = "\n".join(f.read_text(encoding="utf-8", errors="ignore").splitlines()[:3])
                if ADAPTED.search(head) or f.relative_to(repo).as_posix() in ("bin/mise", "bin/mise.cmd"):
                    with self.subTest(repo=repo.name, file=f.relative_to(repo).as_posix()):
                        self.assertIn(f.relative_to(repo).as_posix(), listed)

    def test_lists_only_what_the_repo_holds(self):
        for repo in self.repos:
            text = (repo / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
            for rel in LISTED.findall(text):
                with self.subTest(repo=repo.name, path=rel):
                    self.assertTrue((repo / rel).is_file())
        api = next(r for r in self.repos if r.name == "slotwise-api")
        self.assertNotIn("create-next-app", (api / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8"))

    def test_credit_lines_point_to_the_project_s_own_file(self):
        for repo in self.repos:
            for f in repo.rglob("*"):
                if f.is_file():
                    with self.subTest(file=f.relative_to(self.ws).as_posix()):
                        self.assertNotIn("in Buildstrata", f.read_text(encoding="utf-8", errors="ignore")[:400])


if __name__ == "__main__":
    unittest.main()
