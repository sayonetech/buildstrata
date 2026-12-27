"""
Settings for development: config/settings.py with DJANGO_DEBUG on, and the variables of .env.

The dev server, the tests (pytest.ini) and the type check (mypy.ini) name this module. Never use it on a server.
"""

import os
from pathlib import Path

os.environ.setdefault("DJANGO_DEBUG", "true")

# The app folder's .env (copied from .env.example), for development only: a variable already set wins.
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
if ENV_FILE.is_file():
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        name, sep, value = line.partition("=")
        if sep and name.strip() and not name.lstrip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))

# The .env is read first, so the import comes after it (E402). F403 for a linter that selects it, RUF100 for one
# that does not and would call that noqa unused.
from config.settings import *  # noqa: E402, F403, RUF100
