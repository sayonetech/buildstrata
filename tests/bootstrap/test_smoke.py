"""Which steps smoke.py runs for each pack. Offline: nothing is executed."""

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "stackpacks"))

import smoke  # noqa: E402

STEPS = {
    "fastapi": ["install", "test", "lint", "baseline", "baseline", "format", "format-check", "typecheck"],
    "nestjs": ["install", "test", "lint", "baseline", "baseline", "format", "format-check", "typecheck", "build"],
    "nextjs": ["install", "test", "lint", "build"],
}


class SmokeStepsTest(unittest.TestCase):
    def test_runs_what_generated_ci_runs(self):
        packs = smoke.load_stack_packs(ROOT)
        for name, steps in STEPS.items():
            with self.subTest(name), mock.patch.object(smoke, "run") as run:
                smoke.check_commands(packs[name], ROOT, {})
                self.assertEqual([c.args[0] for c in run.call_args_list], steps)
                install = run.call_args_list[0].args[1]
                self.assertEqual("--locked" in install, name == "fastapi")

    def test_docker_build_runs_only_with_the_flag(self):
        with mock.patch.object(smoke, "smoke") as fake:
            for flags, want in (([], False), (["--docker-build"], True)):
                self.assertEqual(smoke.main(["fastapi", *flags]), 0)
                self.assertEqual(fake.call_args.args[2], want)

    def test_a_step_times_out_before_the_job_does(self):
        self.assertLess(smoke.STEP_TIMEOUT, 30 * 60)


if __name__ == "__main__":
    unittest.main()
