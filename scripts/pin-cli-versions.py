#!/usr/bin/env python3
"""Refresh the pinned versions of the command-line tools `buildstrata:install` installs (ADR 0017).

In defaults/plugins.yaml, an item's `cli` part with a `version:` installs exactly that version: its npm, gem, go or uv
command holds `{version}`, which scripts/build_install_set.py fills in. This script asks each tool's registry for its
newest stable release and rewrites the `version:` lines that moved. Run it before a release
(docs/maintainers/releasing.md), then run scripts/build_install_set.py.

A version written into a command by hand (typescript@6.0.3 for the TypeScript language server) is not refreshed:
it is held there on purpose, and its comment says why. Homebrew, winget and rustup installs are not pinned.

  scripts/pin-cli-versions.py           rewrite the pins that moved
  scripts/pin-cli-versions.py --check   print the pins that moved, change nothing, exit 1 if any did

It exits 2 when it cannot check (a registry it cannot reach or read), so a caller can tell that from moved pins.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "defaults" / "plugins.yaml"
# The package that `{version}` belongs to, by installer: npm `pkg@{version}`, go `module@v{version}`,
# gem `name -v {version}`, uv `name=={version}`.
PACKAGE = [
    ("npm", re.compile(r"npm install -g (?:\S+ )*?(?P<pkg>@?[^\s@]+)@\{version\}")),
    ("go", re.compile(r"go install (?P<pkg>\S+)@v\{version\}")),
    ("gem", re.compile(r"gem install (?P<pkg>\S+) -v \{version\}")),
    ("pypi", re.compile(r"uv tool install (?P<pkg>[^\s=]+)==\{version\}")),
]
# One `cli:` block: its `version:` line, then the command lines up to the next key at this indent or less.
BLOCK = re.compile(r'^(?P<indent> +)version: "(?P<version>[^"]+)"\n(?P<rest>(?:(?P=indent).*\n)+)', re.M)


def package_of(commands: str) -> tuple[str, str] | None:
    """(registry, package) for the command lines of one `cli` block; None when none pins `{version}`."""
    for registry, pattern in PACKAGE:
        if found := pattern.search(commands):
            return registry, found.group("pkg")
    return None


def latest(registry: str, package: str) -> str:
    """The newest stable version of `package` in `registry`."""
    quoted = urllib.parse.quote(package, safe="")
    url = {
        "npm": f"https://registry.npmjs.org/{quoted}/latest",
        "go": f"https://proxy.golang.org/{package}/@latest",
        "gem": f"https://rubygems.org/api/v1/gems/{quoted}.json",
        "pypi": f"https://pypi.org/pypi/{quoted}/json",
    }[registry]
    with urllib.request.urlopen(url, timeout=30) as response:  # noqa: S310 (fixed https registries)
        data = json.load(response)
    version = {
        "npm": lambda d: d["version"],
        "go": lambda d: d["Version"],
        "gem": lambda d: d["version"],
        "pypi": lambda d: d["info"]["version"],
    }[registry](data)
    return version[1:] if registry == "go" and version.startswith("v") else version


def refresh(text: str, lookup=latest) -> tuple[str, list[str]]:
    """`text` with every moved pin rewritten, and one line per moved pin."""
    moved = []

    def one(m: re.Match) -> str:
        found = package_of(m.group("rest"))
        if found is None:
            return m.group(0)
        new = lookup(*found)
        if new == m.group("version"):
            return m.group(0)
        moved.append(f"{found[1]}: {m.group('version')} -> {new}")
        return f'{m.group("indent")}version: "{new}"\n{m.group("rest")}'

    return BLOCK.sub(one, text), moved


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 if a pin moved")
    args = ap.parse_args(argv)
    text = SOURCE.read_text(encoding="utf-8")
    try:
        new, moved = refresh(text)
    except (OSError, ValueError, KeyError) as error:  # a registry down, or an answer we cannot read
        print(f"pin-cli-versions: cannot check: {error}", file=sys.stderr)
        return 2
    for line in moved:
        print(line)
    if not moved:
        print("pin-cli-versions: every pin is current")
        return 0
    if args.check:
        return 1
    SOURCE.write_text(new, encoding="utf-8")
    print("pin-cli-versions: now run scripts/build_install_set.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
