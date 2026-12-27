#!/bin/sh
# Writes the mise launchers every generated repo commits (ADR 0027): templates/mise-launcher/bin/mise and bin/mise.cmd.
# They come from `mise generate install-script` at the mise version Buildstrata pins, and carry the SHA-256 of that
# version's release files, so never edit them by hand: change the pin and run this again.
#
#   scripts/pin-mise-launcher.sh            write them
#   scripts/pin-mise-launcher.sh --check    exit 1 if they differ from what the pin gives (CI, before a release)
#
# It needs a mise to run `generate`. Without one on PATH it installs the pinned mise into a temporary folder through
# the release's install.sh, checked against its hash first (never piped into a shell).
set -eu
cd "$(dirname "$0")/.."
version=2026.12.19
install_sha=109589f6d90f6a9c33f2dd36bf84c12a85daddcb809cbf0b478b2a3eebe048ad
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

mise=$(command -v mise || true)
if [ -z "$mise" ] || [ "$("$mise" --version | cut -d' ' -f1)" != "$version" ]; then
  curl -fsSL -o "$tmp/install.sh" "https://github.com/jdx/mise/releases/download/v$version/install.sh"
  if command -v sha256sum >/dev/null 2>&1; then sum=sha256sum; else sum="shasum -a 256"; fi
  echo "$install_sha  $tmp/install.sh" | $sum -c - >/dev/null
  MISE_VERSION="v$version" MISE_INSTALL_PATH="$tmp/mise" MISE_QUIET=1 sh "$tmp/install.sh" >/dev/null
  mise="$tmp/mise"
fi

mkdir -p "$tmp/out/bin"
(cd "$tmp/out" && "$mise" generate install-script --version "$version" --write ./bin/mise --windows >/dev/null)
if [ "${1:-}" = --check ]; then
  if ! cmp -s "$tmp/out/bin/mise" templates/mise-launcher/bin/mise || ! cmp -s "$tmp/out/bin/mise.cmd" templates/mise-launcher/bin/mise.cmd; then
    echo "templates/mise-launcher/bin/mise* are not what mise $version generates: run scripts/pin-mise-launcher.sh" >&2
    exit 1
  fi
  echo "mise launchers match $version"
  exit 0
fi
mkdir -p templates/mise-launcher/bin
cp "$tmp/out/bin/mise" "$tmp/out/bin/mise.cmd" templates/mise-launcher/bin/
chmod 755 templates/mise-launcher/bin/mise
echo "wrote templates/mise-launcher/bin/mise and bin/mise.cmd for mise $version"
