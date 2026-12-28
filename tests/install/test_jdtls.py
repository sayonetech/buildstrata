"""skills/install/scripts/jdtls.py: jdtls from Eclipse's pinned download when Java 25+ is present (ADR 0043)."""

import hashlib
import io
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

# Run from a git hook, git exports GIT_DIR and more pointing at this repo (#42); keep GIT_EXEC_PATH, git needs it.
for _name in [n for n in os.environ if n.startswith("GIT_") and n != "GIT_EXEC_PATH"]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "skills" / "install" / "scripts"))

import jdtls  # noqa: E402


def tarball() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        data = b"#!/bin/sh\necho jdtls\n"
        info = tarfile.TarInfo("bin/jdtls")
        info.size, info.mode = len(data), 0o755
        tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


class JdtlsTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.bin = Path(tmp.name) / "stubs"
        self.bin.mkdir(parents=True)
        self.home.mkdir()
        self.data = tarball()

    def java(self, version: str):
        stub = self.bin / "java"
        stub.write_text(f"#!/bin/sh\necho 'openjdk version \"{version}\" 2026-10-20' >&2\n")
        stub.chmod(0o755)

    def run_main(self, sha: str):
        fetched = []

        def urlopen(url, timeout=None):
            fetched.append(url)
            return io.BytesIO(self.data)

        argv = ["--version", "1.64.0", "--stamp", "202612071418", "--sha256", sha, "--home", str(self.home)]
        # PATH holds only the stub: a CI runner has a real java in /usr/bin
        with mock.patch.dict(os.environ, {"PATH": str(self.bin)}), mock.patch.object(jdtls, "urlopen", urlopen):
            return jdtls.main(argv), fetched

    def test_jdtls_needs_java_25(self):
        self.java("21.0.5")
        code, fetched = self.run_main(hashlib.sha256(self.data).hexdigest())
        self.assertEqual(code, 3)
        self.assertEqual(fetched, [])

    def test_no_java_means_brew(self):
        code, fetched = self.run_main(hashlib.sha256(self.data).hexdigest())
        self.assertEqual(code, 3)
        self.assertEqual(fetched, [])

    def test_a_python_without_safe_unpacking_falls_back_before_download(self):
        # tarfile's `filter=` (data_filter) came in 3.12 and 3.11.4; the stock macOS python3 is older
        self.java("25.0.5")
        with mock.patch.object(jdtls.tarfile, "data_filter", None, create=True):
            delattr(jdtls.tarfile, "data_filter")
            code, fetched = self.run_main(hashlib.sha256(self.data).hexdigest())
        self.assertEqual(code, 3)
        self.assertEqual(fetched, [])

    def test_checksum_mismatch_installs_nothing(self):
        self.java("25.0.5")
        code, fetched = self.run_main("0" * 64)
        self.assertEqual(code, 1)
        self.assertEqual(len(fetched), 1)
        self.assertFalse((self.home / ".local" / "bin" / "jdtls").exists())
        self.assertFalse((self.home / ".local" / "share" / "buildstrata" / "jdtls").exists())

    def test_installs_and_links(self):
        self.java("25.0.5")
        code, fetched = self.run_main(hashlib.sha256(self.data).hexdigest())
        self.assertEqual(code, 0)
        self.assertEqual(fetched, ["https://download.eclipse.org/jdtls/milestones/1.64.0/jdt-language-server-1.64.0-202612071418.tar.gz"])
        link = self.home / ".local" / "bin" / "jdtls"
        self.assertTrue(link.is_symlink())
        self.assertEqual(link.resolve(), (self.home / ".local/share/buildstrata/jdtls/1.64.0/bin/jdtls").resolve())

    def test_a_reinstall_swaps_in_place_and_leaves_nothing_behind(self):
        self.java("25.0.5")
        sha = hashlib.sha256(self.data).hexdigest()
        self.assertEqual(self.run_main(sha)[0], 0)
        self.assertEqual(self.run_main(sha)[0], 0)
        link = self.home / ".local" / "bin" / "jdtls"
        self.assertTrue(link.resolve().is_file())
        share = self.home / ".local/share/buildstrata/jdtls"
        self.assertEqual(sorted(p.name for p in share.iterdir()), ["1.64.0"])
        self.assertEqual(sorted(p.name for p in link.parent.iterdir()), ["jdtls"])

    def test_never_replaces_a_jdtls_it_did_not_install(self):
        self.java("25.0.5")
        mine = self.home / ".local" / "bin" / "jdtls"
        mine.parent.mkdir(parents=True)
        mine.write_text("#!/bin/sh\n")
        code, _ = self.run_main(hashlib.sha256(self.data).hexdigest())
        self.assertEqual(code, 1)
        self.assertFalse(mine.is_symlink())


class InstallSetJdtlsTest(unittest.TestCase):
    def test_scripts_placeholder_is_the_install_scripts_folder(self):
        import install

        cmd = install.cli_command({"macos": "python3 -I {scripts}/jdtls.py --x", "linux": "python3 -I {scripts}/jdtls.py --x"})
        self.assertIn(str(ROOT / "skills" / "install" / "scripts" / "jdtls.py"), cmd)
        self.assertNotIn("{scripts}", cmd)
        self.assertIsNone(install.cli_command({}))

    def test_plan_uses_the_script_with_brew_as_fallback(self):
        import json

        plan = json.loads((ROOT / "skills" / "install" / "install-set.json").read_text())
        cli = next(i for i in plan["items"] if i["id"] == 98)["cli"]
        for os_key in ("macos", "linux"):
            self.assertIn("{scripts}/jdtls.py", cli[os_key])
            self.assertIn("3621cbc4649c676873676bfde8bcf07bf3ed08da19e04bd98ab8aff5debdf6fd", cli[os_key])
        self.assertIn("brew install jdtls", cli["macos"])
        self.assertNotIn("brew", cli["linux"])


class JdtlsPinTest(unittest.TestCase):
    """The version, stamp and sha256 are held by hand: every copy must agree."""

    def test_every_copy_of_the_pin_agrees(self):
        import json
        import re

        pin = re.compile(r"jdtls\.py --version (\S+) --stamp (\S+) --sha256 ([0-9a-f]{64})")
        texts = [(ROOT / "defaults" / "plugins.yaml").read_text(encoding="utf-8")]
        texts.append(json.dumps(json.loads((ROOT / "skills" / "install" / "install-set.json").read_text(encoding="utf-8"))))
        # Two copies in each source (the macOS and the Linux command): a copy that vanishes or changes shape fails here
        counts = [len(pin.findall(re.sub(r"\s+", " ", t))) for t in texts]
        self.assertEqual(counts, [2, 2])
        found = {m.groups() for t in texts for m in pin.finditer(re.sub(r"\s+", " ", t))}
        self.assertEqual(len(found), 1, found)


if __name__ == "__main__":
    unittest.main()
