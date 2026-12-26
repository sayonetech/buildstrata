"""The smoke run's profiles are valid (no Docker, no toolchains): each pack's profile passes `check --ready`.

A questionnaire change, such as a new option filter, otherwise only shows up when the smoke jobs run in CI.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))

import questionnaire  # noqa: E402
import smoke  # noqa: E402


class SmokeProfilesTest(unittest.TestCase):
    def test_every_pack_profile_is_ready(self):
        qs = questionnaire.load_questions(ROOT / "data" / "questionnaire.yaml")
        defaults = questionnaire.load_defaults(ROOT / "defaults" / "house-defaults.yaml")
        packs = sorted((ROOT / "stack-packs").glob("*/pack.yaml"))
        self.assertTrue(packs)
        for path in packs:
            pack = yaml.safe_load(path.read_text(encoding="utf-8"))
            with self.subTest(pack=pack["id"]):
                profile = smoke.profile_for(pack)
                self.assertEqual(questionnaire.check_profile(qs, profile, defaults, ready=True), [])


if __name__ == "__main__":
    unittest.main()
