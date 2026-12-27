"""Exits 0 once the dev server answers on /healthz: the dev container's health check (docker-compose.yml).

    /app/.venv/bin/python scripts/healthcheck.py

The dev container's runserver always listens on 8000 (pack compose `dev`), whatever PORT the .env sets.
"""

import sys
import urllib.request

URL = "http://127.0.0.1:8000/healthz"


def main() -> int:
    try:
        # the app on this container's loopback, over plain HTTP on purpose; the URL is built here, not read from input
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected, python.lang.security.audit.insecure-transport.urllib.insecure-urlopen.insecure-urlopen
        with urllib.request.urlopen(URL, timeout=3) as response:
            return 0 if response.status == 200 else 1
    except OSError:
        return 1


if __name__ == "__main__":
    sys.exit(main())
