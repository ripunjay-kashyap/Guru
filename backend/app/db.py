from collections.abc import Iterator
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import Session, sessionmaker

from app.config import BACKEND_DIR, get_settings


def _connect(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return create_engine(url, pool_pre_ping=True)
    if parsed.database and parsed.database != ":memory:":
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False})

    mode = get_settings().sqlite_journal_mode.upper()
    journal = mode if mode in {"WAL", "DELETE", "TRUNCATE", "MEMORY"} else "WAL"

    @event.listens_for(engine, "connect")
    def configure(connection: Any, _: Any) -> None:
        cursor = connection.cursor()
        for pragma in (f"journal_mode={journal}", "foreign_keys=ON", "busy_timeout=8000", "synchronous=NORMAL"):
            cursor.execute(f"PRAGMA {pragma}")
        cursor.close()

    return engine


engine = _connect(get_settings().database_url)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def migrate() -> None:
    """Brings the database up to the latest schema. Safe to run on every start."""
    from alembic import command
    from alembic.config import Config

    packaged = Path(__file__).parent / "migrations"
    config = Config()
    config.set_main_option("script_location", str(packaged if packaged.exists() else BACKEND_DIR / "migrations"))
    command.upgrade(config, "head")
