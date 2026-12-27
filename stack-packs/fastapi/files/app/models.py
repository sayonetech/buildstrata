"""The app's models. Alembic reads Base.metadata from here, so import every model module in this file.

    from sqlalchemy.orm import Mapped, mapped_column

    class Thing(Base):
        __tablename__ = "things"
        id: Mapped[int] = mapped_column(primary_key=True)
        name: Mapped[str]

https://docs.sqlalchemy.org/en/20/orm/declarative_tables.html
"""

from app.db import Base

__all__ = ["Base"]
