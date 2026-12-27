"""Which steps smoke.py runs for each pack. Offline: nothing is executed."""

import json
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "stackpacks"))

import smoke  # noqa: E402

COVERAGE = ["coverage", "coverage-gate", "coverage-gate-all"]  # #54: the gate as CI runs it, then the whole app
STEPS = {
    "fastapi": ["install", "test", *COVERAGE, "lint", "baseline", "baseline", "format", "format-check", "typecheck"],
    "nestjs": ["install", "test", *COVERAGE, "lint", "baseline", "baseline", "format", "format-check", "typecheck", "build"],
    "nextjs": [
        "install",
        "test",
        *COVERAGE,
        "lint",
        "baseline",
        "baseline",
        "format",
        "format-check",
        "typecheck",
        "build",
        "e2e-browser",
        "e2e",
    ],
}


class SmokeStepsTest(unittest.TestCase):
    def test_runs_what_generated_ci_runs(self):
        packs = smoke.load_stack_packs(ROOT)
        for name, steps in STEPS.items():
            with self.subTest(name), mock.patch.object(smoke, "run") as run, tempfile.TemporaryDirectory() as tmp:
                repo = Path(tmp)  # a generated repo with a gate, as the test profile makes
                (repo / ".buildstrata").mkdir()
                (repo / ".buildstrata" / "coverage.json").write_text(json.dumps({"question": "H1b" if name == "nextjs" else "H1"}))
                smoke.check_commands(packs[name], repo, {})
                self.assertEqual([c.args[0] for c in run.call_args_list], steps)
                highest = run.call_args_list[4].args[1][-1]  # coverage-gate-all: the highest whole-app target
                self.assertEqual(highest, "80" if name == "nextjs" else "90")
                install = run.call_args_list[0].args[1]
                self.assertEqual("--locked" in install, name == "fastapi")

    def test_docker_build_runs_only_with_the_flag(self):
        with mock.patch.object(smoke, "smoke") as fake:
            for flags, want in (([], False), (["--docker-build"], True)):
                self.assertEqual(smoke.main(["fastapi", *flags]), 0)
                self.assertEqual(fake.call_args.args[2], want)

    def test_a_template_pack_has_no_create_step_and_its_image_is_run(self):
        packs = smoke.load_stack_packs(ROOT)

        def steps(name):
            def fake_run(step, argv, cwd, env):
                if step == "generate":  # what smoke() looks for on disk
                    repo = cwd / f"smoke-{name}"
                    (repo / ".buildstrata").mkdir(parents=True)
                    (repo / ".buildstrata" / "stack.json").touch()
                    (repo / "Dockerfile").touch()
                if step == "docker-build":
                    Path(argv[argv.index("--iidfile") + 1]).write_text("sha256:1")

            with tempfile.TemporaryDirectory() as tmp, mock.patch.object(smoke, "run", side_effect=fake_run) as run:
                with (
                    mock.patch.object(smoke, "check_health"),
                    mock.patch.object(smoke, "check_image") as image,
                    mock.patch.object(smoke, "check_coverage"),
                ):
                    smoke.smoke(packs[name], Path(tmp), docker_build=True)
            return [c.args[0] for c in run.call_args_list], image.call_count

        for name, create, images in (("go", False, 1), ("rust", False, 1), ("fastapi", True, 0)):
            with self.subTest(name):
                ran, image_runs = steps(name)
                self.assertEqual("create" in ran, create)
                self.assertEqual(image_runs, images)

    def test_a_step_times_out_before_the_job_does(self):
        self.assertLess(smoke.STEP_TIMEOUT, 30 * 60)


class PortFreeTest(unittest.TestCase):
    def test_a_port_held_by_a_local_server_is_busy(self):
        with socket.socket() as server:
            server.bind(("127.0.0.1", 0))
            server.listen()
            self.assertFalse(smoke.port_free(server.getsockname()[1]))

    def test_a_port_bound_but_not_listening_is_busy(self):
        with socket.socket() as held:
            held.bind(("127.0.0.1", 0))
            self.assertFalse(smoke.port_free(held.getsockname()[1]))

    def test_a_closed_port_is_free(self):
        port = smoke.free_port()
        self.assertTrue(smoke.port_free(port))


if __name__ == "__main__":
    unittest.main()
