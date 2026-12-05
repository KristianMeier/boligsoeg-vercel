from collections.abc import Iterator
from pathlib import Path

from sqlalchemy.engine import Engine
from sqlalchemy.pool import NullPool
from sqlmodel import Session, SQLModel, create_engine

from .config import get_settings

_engine: Engine | None = None
_initialized = False


def normalize_url(url: str) -> str:
    """Neon/Vercel giver 'postgres://' – SQLAlchemy vil have en driver."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        url = normalize_url(get_settings().database_url)
        if url.startswith("sqlite:///"):
            path = url.removeprefix("sqlite:///")
            if path and path != ":memory:":
                Path(path).parent.mkdir(parents=True, exist_ok=True)
            _engine = create_engine(url, connect_args={"check_same_thread": False})
        else:
            # Serverless: ingen pool på tværs af frosne instanser; Neons pooler klarer det.
            _engine = create_engine(
                url, poolclass=NullPool, pool_pre_ping=True, connect_args={"options": "-c timezone=UTC"}
            )
    return _engine


def reset_engine() -> None:
    global _engine, _initialized
    _engine = None
    _initialized = False


def init_db() -> None:
    global _initialized
    if _initialized:
        return
    from . import models  # noqa: F401

    SQLModel.metadata.create_all(get_engine())
    _initialized = True


def get_session() -> Iterator[Session]:
    init_db()
    with Session(get_engine()) as session:
        yield session
