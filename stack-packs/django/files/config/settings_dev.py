"""
Settings for development: config/settings.py with DJANGO_DEBUG on.

The dev server, the tests (pytest.ini) and the type check (mypy.ini) name this module. Never use it on a server.
"""

import os

os.environ.setdefault("DJANGO_DEBUG", "true")

# F403 for a linter that selects it, RUF100 for one that does not and would call that noqa unused.
from config.settings import *  # noqa: F403, RUF100
