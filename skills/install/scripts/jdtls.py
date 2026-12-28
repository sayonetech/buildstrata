#!/usr/bin/env python3
"""Install jdtls from Eclipse's pinned download when a Java 25 or newer is already on PATH (ADR 0043).

Homebrew's jdtls brings its own JDK (about 374 MB with its dependencies), which jdtls does not use when the project's
Java is already there. This installs the same release Homebrew uses, checked against its published sha256, under
`~/.local/share/buildstrata/jdtls/<version>`, and links its `bin/jdtls` into `~/.local/bin`.

Exit codes: 0 installed; 1 the download, the checksum or the link failed (nothing half-installed is left); 3 no Java
25 or newer on PATH, so the caller installs Homebrew's jdtls instead. Standard library only.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from urllib.request import urlopen

MIN_JAVA = 25  # jdtls's own floor
URL = "https://download.eclipse.org/jdtls/milestones/{version}/jdt-language-server-{version}-{stamp}.tar.gz"


def java_major() -> int | None:
    """The major version of the `java` on PATH, or None when there is none or it prints no version."""
    java = shutil.which("java")
    if not java:
        return None
    try:
        p = subprocess.run([java, "-version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    m = re.search(r'version "(\d+)(?:\.(\d+))?', p.stderr + p.stdout)
    if not m:
        return None
    major = int(m.group(1))
    return int(m.group(2) or 0) if major == 1 else major  # "1.8.0" is Java 8


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--version", required=True)
    ap.add_argument("--stamp", required=True)
    ap.add_argument("--sha256", required=True)
    ap.add_argument("--home", default=str(Path.home()))
    a = ap.parse_args(argv)

    major = java_major()
    if major is None or major < MIN_JAVA:
        found = f"Java {major}" if major else "no Java"
        print(f"jdtls needs Java {MIN_JAVA} or newer; PATH has {found}.", file=sys.stderr)
        return 3
    if not hasattr(tarfile, "data_filter"):  # safe unpacking (`filter="data"`) needs Python 3.12, or 3.11.4+
        print(f"jdtls unpacks safely only with Python 3.11.4 or newer; this is {sys.version.split()[0]}.", file=sys.stderr)
        return 3

    home = Path(a.home)
    link = home / ".local" / "bin" / "jdtls"
    if link.exists() and not link.is_symlink():
        print(f"{link} exists and was not installed by Buildstrata; leaving it. Remove it to install jdtls {a.version}.", file=sys.stderr)
        return 1
    dest = home / ".local" / "share" / "buildstrata" / "jdtls" / a.version
    url = URL.format(version=a.version, stamp=a.stamp)
    with tempfile.TemporaryDirectory() as tmp:
        archive = Path(tmp) / "jdtls.tar.gz"
        try:
            with urlopen(url, timeout=300) as r, archive.open("wb") as f:
                shutil.copyfileobj(r, f)
        except OSError as e:
            print(f"could not download {url}: {e}", file=sys.stderr)
            return 1
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        if digest != a.sha256.lower():
            print(f"{url}: sha256 {digest} is not the pinned {a.sha256}; nothing installed.", file=sys.stderr)
            return 1
        unpacked = Path(tmp) / "jdtls"
        try:
            with tarfile.open(archive) as tar:
                tar.extractall(unpacked, filter="data")
        except (tarfile.TarError, OSError) as e:
            print(f"could not unpack {url}: {e}", file=sys.stderr)
            return 1
        if not (unpacked / "bin" / "jdtls").is_file():
            print(f"{url}: no bin/jdtls inside; nothing installed.", file=sys.stderr)
            return 1
        # Move it next to the target, then swap by rename: the old install stays usable until the new one is in.
        dest.parent.mkdir(parents=True, exist_ok=True)
        new, old = dest.with_name(f".{dest.name}.new"), dest.with_name(f".{dest.name}.old")
        for stale in (new, old):
            if stale.exists():
                shutil.rmtree(stale)
        shutil.move(str(unpacked), new)
        if dest.exists():
            dest.rename(old)
        new.rename(dest)
        if old.exists():
            shutil.rmtree(old)
    link.parent.mkdir(parents=True, exist_ok=True)
    tmp_link = link.with_name(f".{link.name}.new")
    if tmp_link.is_symlink() or tmp_link.exists():
        tmp_link.unlink()
    tmp_link.symlink_to(dest / "bin" / "jdtls")
    os.replace(tmp_link, link)  # one step: the link always points at an install
    print(f"jdtls {a.version} installed in {dest}, linked from {link}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
