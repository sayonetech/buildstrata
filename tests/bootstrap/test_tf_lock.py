"""#134: the bootstrap's first run creates the infra repo's Terraform lock files, so they are in the first commit.

Fake `make` and `terraform` commands on PATH stand in for the real ones; nothing is downloaded.
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills" / "bootstrap" / "scripts" / "tf_lock.py"


def run(repo: Path, bin_dir: Path, path_extra: str = "", timeout: str | None = None) -> dict:
    env = {**os.environ, "PATH": f"{bin_dir}{os.pathsep}/usr/bin{os.pathsep}/bin{path_extra}"}
    if timeout:
        env["BUILDSTRATA_TF_LOCK_TIMEOUT"] = timeout
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), str(repo)], env=env, capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def tool(folder: Path, name: str, body: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text("#!/bin/bash\n" + body)
    (folder / name).chmod(0o755)


class TfLockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.tmp)], check=False))
        self.bin = self.tmp / "bin"
        self.bin.mkdir()

    def infra_repo(self, monorepo=False) -> tuple[Path, Path]:
        repo = self.tmp / "repo"
        tf = repo / "infra" if monorepo else repo
        (tf / "bootstrap").mkdir(parents=True)
        (tf / "versions.tf").write_text("terraform {}\n")
        target = "tf-lock" if monorepo else "lock"
        (repo / "Makefile").write_text(f".PHONY: {target}\n{target}:\n\t@true\n")
        return repo, tf

    def fake_make_that_locks(self, tf: Path, log: Path) -> None:
        tool(self.bin, "terraform", "exit 0\n")
        tool(
            self.bin,
            "make",
            f'echo "make $*" >> {log}\ntouch {tf}/.terraform.lock.hcl {tf}/bootstrap/.terraform.lock.hcl\n',
        )

    def test_locks_both_roots_with_the_repos_own_target(self):
        repo, tf = self.infra_repo()
        log = self.tmp / "make.log"
        self.fake_make_that_locks(tf, log)
        out = run(repo, self.bin)
        self.assertEqual(out, {"locked": [".terraform.lock.hcl", "bootstrap/.terraform.lock.hcl"]})
        self.assertEqual(log.read_text().split(), ["make", "-C", str(repo.resolve()), "lock"])

    def test_a_monorepo_uses_its_tf_target_and_folder(self):
        repo, tf = self.infra_repo(monorepo=True)
        log = self.tmp / "make.log"
        self.fake_make_that_locks(tf, log)
        out = run(repo, self.bin)
        self.assertEqual(out, {"locked": ["infra/.terraform.lock.hcl", "infra/bootstrap/.terraform.lock.hcl"]})
        self.assertIn("tf-lock", log.read_text())

    def test_no_terraform_leaves_the_readme_step(self):
        repo, _ = self.infra_repo()
        tool(self.bin, "make", "exit 0\n")
        out = run(repo, self.bin)
        self.assertEqual(set(out), {"left"})
        self.assertIn("Terraform is not installed", out["left"])

    def test_a_failed_lock_says_why_and_leaves_no_half_files(self):
        repo, tf = self.infra_repo()
        tool(self.bin, "terraform", "exit 0\n")
        tool(self.bin, "make", f"touch {tf}/.terraform.lock.hcl\necho 'Failed to query available provider packages' >&2\nexit 2\n")
        out = run(repo, self.bin)
        self.assertIn("Failed to query available provider packages", out["left"])
        self.assertFalse((tf / ".terraform.lock.hcl").exists())

    def test_a_timeout_stops_terraform_too(self):
        # make's children (terraform) must not go on and write a lock file after the cleanup.
        repo, tf = self.infra_repo()
        tool(self.bin, "terraform", "exit 0\n")
        tool(self.bin, "make", f"(sleep 2; touch {tf}/.terraform.lock.hcl) &\nsleep 30\n")
        out = run(repo, self.bin, timeout="1")
        self.assertIn("took longer than 1 s", out["left"])
        time.sleep(3)
        self.assertFalse((tf / ".terraform.lock.hcl").exists())

    def test_a_demo_makes_no_lock_files(self):
        # The demo's workspace profile starts with "# Buildstrata demo" (SKILL.md, Demo): it downloads nothing.
        repo, tf = self.infra_repo()
        (repo.parent / "project-profile.yaml").write_text("# Buildstrata demo\nproject: {}\n")
        log = self.tmp / "make.log"
        self.fake_make_that_locks(tf, log)
        self.assertEqual(run(repo, self.bin), {})
        self.assertFalse(log.exists())

    def test_the_reason_is_terraforms_error_line(self):
        repo, _ = self.infra_repo()
        tool(self.bin, "terraform", "exit 0\n")
        boxed = "\\n│ \\033[31mError: \\033[0mModule not installed\\n│\\n│ Run terraform init.\\n╵"
        tool(self.bin, "make", f"printf '{boxed}\\n' >&2\nexit 2\n")
        self.assertEqual(run(repo, self.bin), {"left": "Error: Module not installed"})

    def test_the_lock_target_installs_the_modules_first(self):
        sys.path.insert(0, str(ROOT / "skills" / "bootstrap" / "scripts"))
        import infra  # noqa: PLC0415

        recipe = next(t for t in infra.TARGETS if t[0] == "lock")[2]
        self.assertIn("init -backend=false", recipe[0])
        self.assertIn("bootstrap init -backend=false", recipe[1])
        self.assertTrue(all("providers lock" in line for line in recipe[2:]))

    def test_lock_files_already_there_are_kept(self):
        repo, tf = self.infra_repo()
        (tf / ".terraform.lock.hcl").write_text("kept\n")
        (tf / "bootstrap" / ".terraform.lock.hcl").write_text("kept\n")
        tool(self.bin, "terraform", "exit 0\n")
        tool(self.bin, "make", "exit 9\n")
        out = run(repo, self.bin)
        self.assertEqual(out, {"locked": [".terraform.lock.hcl", "bootstrap/.terraform.lock.hcl"]})
        self.assertEqual((tf / ".terraform.lock.hcl").read_text(), "kept\n")

    def test_a_repo_without_terraform_files_is_not_an_infra_repo(self):
        repo = self.tmp / "web"
        repo.mkdir()
        out = run(repo, self.bin)
        self.assertEqual(out, {})

    def test_the_skill_runs_it_before_the_first_commit(self):
        text = (ROOT / "skills" / "bootstrap" / "references" / "generation.md").read_text()
        self.assertLess(text.index("scripts/tf_lock.py"), text.index('commit -m "chore: bootstrap from buildstrata"'))


class TimeoutSettingTest(unittest.TestCase):
    """#176: a malformed BUILDSTRATA_TF_LOCK_TIMEOUT falls back to the default instead of raising."""

    def test_malformed_or_missing_values_fall_back(self):
        sys.path.insert(0, str(SCRIPT.parent))
        import tf_lock

        for value in ("abc", "", "-5", "0"):
            with self.subTest(value=value):
                self.assertEqual(tf_lock.timeout({"BUILDSTRATA_TF_LOCK_TIMEOUT": value}), 1500)
        self.assertEqual(tf_lock.timeout({}), 1500)
        self.assertEqual(tf_lock.timeout({"BUILDSTRATA_TF_LOCK_TIMEOUT": "7"}), 7)


if __name__ == "__main__":
    unittest.main()
