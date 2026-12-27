"""Version 1 of the API: every route under /api/v1, no trailing slash.

Add each part of the API as its own router module and include it here:

    from app.api import bookings
    router.include_router(bookings.router, prefix="/bookings", tags=["bookings"])

A breaking change goes into a new version (/api/v2) with notice before v1 is removed. List endpoints take
`limit` (default 25, at most 100) and `offset`: see `Page` in app/api/pagination.py.
"""

from fastapi import APIRouter

router = APIRouter(prefix="/api/v1")
