"""Database engine and session factory shared by every module of the monolith."""

import logging
import time
from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


SessionLocal = sessionmaker(expire_on_commit=False)
_engine: Engine | None = None


def init_engine(url: str) -> Engine:
    global _engine
    _engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)
    SessionLocal.configure(bind=_engine)
    return _engine


def engine() -> Engine:
    if _engine is None:
        raise RuntimeError("database engine not initialised")
    return _engine


def wait_for_database(eng: Engine, timeout_s: float = 180.0) -> None:
    """Block until PostgreSQL accepts connections (the operator may still be bootstrapping)."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with eng.connect() as conn:
                conn.execute(text("SELECT 1"))
            return
        except Exception as exc:  # noqa: BLE001 - any failure means "not ready yet"
            if time.monotonic() > deadline:
                raise
            log.info("database not ready yet: %s", exc)
            time.sleep(2)


def get_session() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session
