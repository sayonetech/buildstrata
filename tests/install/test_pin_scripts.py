"""The pin scripts tell "pins moved" (exit 1) from "could not check" (exit 2): the monthly pins workflow reads it (ADR 0031)."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


def load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PinCliVersionsTest(unittest.TestCase):
    def setUp(self):
        self.script = load("pin-cli-versions")

    def run_main(self, lookup):
        # refresh() takes `latest` as a default argument, bound when it was defined
        with mock.patch.object(self.script.refresh, "__defaults__", (lookup,)), contextlib.redirect_stdout(io.StringIO()):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                return self.script.main(["--check"]), err.getvalue()

    def test_an_unreachable_registry_exits_2(self):
        def down(registry, package):
            raise urllib.error.URLError("no network")

        code, err = self.run_main(down)
        self.assertEqual(code, 2)
        self.assertIn("cannot check", err)

    def test_moved_pins_exit_1_and_current_pins_exit_0(self):
        self.assertEqual(self.run_main(lambda registry, package: "0.0.0-moved")[0], 1)
        current = {}
        text = self.script.SOURCE.read_text(encoding="utf-8")
        for m in self.script.BLOCK.finditer(text):
            if found := self.script.package_of(m.group("rest")):
                current[found] = m.group("version")
        self.assertEqual(self.run_main(lambda registry, package: current[(registry, package)])[0], 0)


class PinBaseImagesTest(unittest.TestCase):
    def test_no_docker_exits_2(self):
        script = load("pin-base-images")
        with mock.patch.object(script.shutil, "which", return_value=None), mock.patch.object(sys, "argv", ["x", "--check"]):
            with contextlib.redirect_stderr(io.StringIO()) as err, self.assertRaises(SystemExit) as stop:
                script.main()
        self.assertEqual(stop.exception.code, 2)
        self.assertIn("docker is not installed", err.getvalue())


if __name__ == "__main__":
    unittest.main()
