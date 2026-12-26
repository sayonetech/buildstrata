#!/bin/sh
# Written by Buildstrata from .buildstrata/tools.json: `make setup` runs it first.
# It checks that each program setup needs is installed, and names every missing one with how to get it.
missing=0
need() { # program, what to print
  if ! command -v "$1" >/dev/null 2>&1; then
    [ "$missing" = 0 ] && echo "make setup needs programs that are not installed:"
    echo "  - $2"
    missing=1
  fi
}
need uv 'uv: https://docs.astral.sh/uv/getting-started/installation/ (uv then installs Python 3.11 or later)'
need lefthook 'Lefthook: npm install -g lefthook (or https://lefthook.dev/installation/)'
if [ "$missing" = 1 ]; then
  echo "Install them, then run make setup again."
  exit 1
fi
