"""Database connection (SQLite, one file: backend/larder.db)."""

from collections.abc import Iterator

from alembic import command
from alembic.config import Config
from sqlmodel import Session, create_engine

from app.config import BACKEND_DIR, settings

# check_same_thread=False: FastAPI may use a connection from another thread (SQLite default forbids it).
_connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=_connect_args)


def migrate() -> None:
    """Creates or updates the tables. Runs at every start, so there is no separate setup step and no data is lost."""
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    command.upgrade(cfg, "head")


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one database session per request."""
    with Session(engine) as session:
        yield session
