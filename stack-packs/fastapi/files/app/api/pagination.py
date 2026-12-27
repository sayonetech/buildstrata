"""Pagination for list endpoints: `?limit=25&offset=0`, at most 100 per page.

@router.get("")
def list_things(page: Annotated[Page, Depends()], session: ...) -> list[ThingOut]:
    return session.scalars(select(Thing).limit(page.limit).offset(page.offset)).all()
"""

from typing import Annotated

from fastapi import Query

DEFAULT_LIMIT = 25
MAX_LIMIT = 100


class Page:
    def __init__(
        self,
        limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> None:
        self.limit = limit
        self.offset = offset
