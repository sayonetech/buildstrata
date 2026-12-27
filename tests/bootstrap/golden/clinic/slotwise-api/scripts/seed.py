"""Seed data for local and staging (F16): `make seed`. Staging gets no real personal data.
Seed code must be safe to run twice: insert only what is missing.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # the app's folder, so `app` imports

from app.db import SessionLocal


def main() -> None:
    with SessionLocal() as session:
        # Add rows here once the app has models, for example:
        #     if not session.scalar(select(Thing).where(Thing.name == "Example")):
        #         session.add(Thing(name="Example"))
        session.commit()
    print("No seed data yet: add seed code here once the app has models.")


if __name__ == "__main__":
    main()
