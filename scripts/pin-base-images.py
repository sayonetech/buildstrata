#!/usr/bin/env python3
"""Refresh the base-image digests in the stack packs' Dockerfiles (ADR 0011).

Every `FROM image:tag@sha256:<digest>` line (and `COPY --from=image:tag@sha256:<digest>`) in
stack-packs/*/files/Dockerfile.tmpl is pinned to the image index
digest of its tag, which covers every platform. This script reads each tag's current index digest with
`docker buildx imagetools inspect` and rewrites the lines whose digest moved. Run it before a release
(docs/maintainers/releasing.md); the stack-packs smoke then builds every image with the new pins.

  scripts/pin-base-images.py           rewrite the pins that moved
  scripts/pin-base-images.py --check   print the pins that moved, change nothing, exit 1 if any did

It exits 2 when it cannot check (no docker, an image it cannot inspect), so a caller can tell that from moved pins.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# FROM [--platform=...] image:tag@digest, and COPY --from=image:tag@digest; keywords in any case, as Docker reads them
FROM = re.compile(
    r"^((?:FROM(?:\s+--platform=\S+)?|COPY\s+--from=)\s*)(?P<image>[^\s@=]+:[^\s@]+)@(?P<digest>sha256:[0-9a-f]{64})",
    re.M | re.I,
)
DIGEST = re.compile(r"^Digest:\s+(sha256:[0-9a-f]{64})\s*$", re.M)


def fail(message: str) -> None:
    """Stop with exit 2: the check could not run (exit 1 means pins moved)."""
    print(message, file=sys.stderr)
    sys.exit(2)


def index_digest(image: str) -> str:
    """The digest of `image`'s image index: the first `Digest:` line, before the per-platform manifests."""
    if not shutil.which("docker"):
        fail("pin-base-images: docker is not installed (the script runs `docker buildx imagetools inspect`)")
    done = subprocess.run(["docker", "buildx", "imagetools", "inspect", image], capture_output=True, text=True, check=False)
    if done.returncode != 0:
        fail(f"pin-base-images: cannot inspect {image}: {done.stderr.strip()}")
    found = DIGEST.search(done.stdout)
    if not found:
        fail(f"pin-base-images: no Digest: line for {image}")
    return found.group(1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report moved pins without changing files")
    args = parser.parse_args()
    current: dict[str, str] = {}
    moved = 0
    for path in sorted(ROOT.glob("stack-packs/*/files/Dockerfile.tmpl")):
        text = path.read_text(encoding="utf-8")
        for m in FROM.finditer(text):
            image = m.group("image")
            if image not in current:
                current[image] = index_digest(image)
            if current[image] != m.group("digest"):
                moved += 1
                print(f"{path.relative_to(ROOT)}: {image} {m.group('digest')[:19]}... -> {current[image][:19]}...")
        if not args.check:
            new = FROM.sub(lambda m: f"{m.group(1)}{m.group('image')}@{current[m.group('image')]}", text)
            if new != text:
                path.write_text(new, encoding="utf-8")
    print(f"pin-base-images: {len(current)} images, {moved} pins moved" + ("" if args.check else ", files updated"))
    return 1 if args.check and moved else 0


if __name__ == "__main__":
    sys.exit(main())
