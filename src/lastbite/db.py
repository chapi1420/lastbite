"""Database engine and sessions."""

from collections.abc import Iterator

from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from lastbite.config import settings

_engine = None


def get_engine(url: str | None = None):
    global _engine
    if _engine is None or url:
        _engine = create_engine(url or settings.database_url, connect_args={"check_same_thread": False})

        @event.listens_for(_engine, "connect")
        def _foreign_keys(conn, _):
            conn.execute("PRAGMA foreign_keys=ON")

    return _engine


def init_db(url: str | None = None) -> None:
    from lastbite import models  # noqa: F401  (register tables)

    SQLModel.metadata.create_all(get_engine(url))


def session() -> Iterator[Session]:
    with Session(get_engine()) as s:
        yield s
