"""`make shell`: a Python prompt with the app loaded (`python -i scripts/shell.py`).

>>> session.scalars(select(Thing)).all()
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the app's folder, so `app` imports

from sqlalchemy import select  # noqa: F401

import app.models as models  # noqa: F401
from app.db import SessionLocal, engine
from app.main import app  # noqa: F401
from app.settings import get_settings

settings = get_settings()
session = SessionLocal()
print(f"app, settings, models, select, session ({settings.app_env}, {engine.url.render_as_string(hide_password=True)})")
