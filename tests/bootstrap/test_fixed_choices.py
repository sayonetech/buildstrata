"""ADR 0040: what a stack pack fixes whatever the answers say, listed before approval so it can be held against the
requirements ("Not as written in the requirements")."""

from __future__ import annotations

import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import packs  # noqa: E402
import preview  # noqa: E402
import questionnaire  # noqa: E402

PACKS = packs.load_packs(ROOT / "stack-packs")


class FixedChoicesTest(unittest.TestCase):
    def test_health_and_readiness_are_fixed_choices(self):
        django = packs.fixed_choices(PACKS["django"])
        self.assertTrue(any("/healthz" in c and "8000" in c for c in django), django)
        self.assertTrue(any("/readyz" in c for c in django), django)
        self.assertFalse(any("/readyz" in c for c in packs.fixed_choices(PACKS["react-vite"])))

    def test_a_mobile_pack_without_health_fixes_only_what_it_lists(self):
        self.assertFalse(any("/healthz" in c for c in packs.fixed_choices(PACKS["flutter"])))

    def test_every_server_pack_with_readyz_says_so(self):
        for name, pack in PACKS.items():
            folder = ROOT / "stack-packs" / name / "files"
            serves = any("readyz" in p.read_text(encoding="utf-8", errors="ignore") for p in folder.rglob("*") if p.is_file())
            with self.subTest(pack=name):
                self.assertEqual(serves, any("/readyz" in c for c in packs.fixed_choices(pack)))

    def test_server_packs_list_their_error_body_rate_limit_and_layout(self):
        """ADR 0040 names these: the packs emit them whatever D16 (error format) and G7 (rate limit) say."""
        for name, pack in PACKS.items():
            if not any("/readyz" in c for c in packs.fixed_choices(pack)):
                continue  # not a server: a web or mobile client parses problem details, it does not send them
            folder = ROOT / "stack-packs" / name / "files"
            code = [p for p in folder.rglob("*") if p.is_file() and "docs" not in p.relative_to(folder).parts]
            text = "\n".join(p.read_text(encoding="utf-8", errors="ignore") for p in code)
            fixed = " ".join(packs.fixed_choices(pack))
            with self.subTest(pack=name):
                self.assertEqual("problem+json" in text or "9457" in text, "RFC 9457" in fixed)
                if "RFC 9457" in fixed:
                    self.assertIn("Rate limit", fixed)
                    self.assertIn("Folder layout", fixed)

    def test_fixed_must_be_one_line_strings(self):
        base = dict(PACKS["react-vite"])
        for bad in ("Layout: src/", [], ["two\nlines"], [""], [1]):
            with self.subTest(bad=bad):
                problems = packs.pack_problems({**base, "fixed": bad}, None)
                self.assertTrue(any("fixed" in p for p in problems), problems)
        self.assertFalse([p for p in packs.pack_problems({**base, "fixed": ["Layout: src/"]}, None) if "fixed" in p])


class PreviewFixedTest(unittest.TestCase):
    def test_preview_lists_each_repos_fixed_choices(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        ws = Path(tmp.name)
        profile = ws / "project-profile.yaml"
        shutil.copy(FIXTURES / "profile-approved.yaml", profile)
        part = preview.fixed_part(profile, ROOT)
        self.assertIn("slotwise-api", part["repos"])
        text = "\n".join(preview.fixed_text(part))
        self.assertIn("Fixed by the stack packs", text)
        self.assertIn("Not as written in the requirements", text)
        self.assertIn("/healthz", text)


class RequirementsBeatDefaultsTest(unittest.TestCase):
    """A never-asked question the requirements answer keeps the requirements' answer (ADR 0040)."""

    def setUp(self):
        self.qs = questionnaire.load_questions(ROOT / "data" / "questionnaire.yaml")
        self.defaults = questionnaire.load_defaults(ROOT / "defaults" / "house-defaults.yaml")
        d16 = next(q for q in self.qs if q["id"] == "D16")
        self.assertEqual(d16.get("ask_if"), "never")
        self.value = d16["options"][-1] if d16.get("options") else "From the PRD"
        b4 = next(q for q in self.qs if q["id"] == "B4")
        self.profile = {
            "answers": {
                "B4": {"value": b4["options"][0], "source": "user"},
                "D16": {"value": self.value, "source": "prd", "quote": "a PRD line", "confirmed": True},
            }
        }

    def test_no_house_default_is_owed_for_a_prd_answer(self):
        self.assertNotIn("D16", questionnaire.unasked_defaults(self.qs, self.profile, self.defaults))

    def test_the_summary_shows_it_as_from_the_prd(self):
        data = questionnaire.summary(self.qs, self.profile, self.defaults, Path(tempfile.gettempdir()))
        self.assertIn("D16", [e["id"] for e in data["prd"]])
        self.assertNotIn("D16", [e["id"] for e in data["not_asked"]])
