# Adapted from fastapi-new, Copyright (c) 2025 Sebastián Ramírez (MIT); see stack-packs/THIRD_PARTY_NOTICES.md in Buildstrata.
from fastapi import FastAPI

app = FastAPI()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
