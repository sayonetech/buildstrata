"""Development: debug on, the app's .env loaded, the API docs page on. Never use it on a server."""

import importlib.util
from pathlib import Path

import environ

# The app folder's .env (copied from .env.example), read before base reads the environment. A variable already set
# in the environment wins.
environ.Env.read_env(Path(__file__).resolve().parent.parent.parent / ".env")

from .base import *  # noqa: E402, F403
from .base import INSTALLED_APPS, MIDDLEWARE, env  # noqa: E402

DEBUG = True
SECRET_KEY = env("DJANGO_SECRET_KEY", default="") or "dev-only-not-secret"
ALLOWED_HOSTS = ["*"]
API_DOCS_ENABLED = env.bool("API_DOCS_ENABLED", default=True)
# DATABASE_URL unset: the local SQLite file. apps.common says so once at startup, because the services in Docker
# (make up) may run a database this process is not using.
WARN_DATABASE_FALLBACK = not env("DATABASE_URL", default="")

# Django Debug Toolbar, when it is installed (a dev dependency, so not in the Docker image).
if importlib.util.find_spec("debug_toolbar"):
    INSTALLED_APPS = [*INSTALLED_APPS, "debug_toolbar"]
    MIDDLEWARE = [*MIDDLEWARE, "debug_toolbar.middleware.DebugToolbarMiddleware"]
    INTERNAL_IPS = ["127.0.0.1"]
