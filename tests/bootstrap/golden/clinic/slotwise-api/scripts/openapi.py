"""Writes openapi.json, the API's OpenAPI 3.1 document, from the code: `uv run python scripts/openapi.py`.

Run it after every API change and commit the file: tests/test_openapi.py fails while it differs from the code, and
web and mobile clients and the api-contract-checker read it.
"""

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))  # the app's folder, so `app` imports
os.environ["APP_ENV"] = "test"  # the schema never depends on a developer's .env

from app.main import create_app  # noqa: E402


def main() -> None:
    schema = create_app().openapi()
    (ROOT / "openapi.json").write_text(json.dumps(schema, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print("wrote openapi.json")


if __name__ == "__main__":
    main()
