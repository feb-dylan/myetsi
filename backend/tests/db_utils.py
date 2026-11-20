"""Test databases built by the real Alembic migrations (not create_all)."""

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import make_engine
from app.db.migrate import BACKEND_DIR
from app.db.seed import ensure_curriculum


def migrated_engine(directory: Path, name: str = "test.db") -> Engine:
    engine = make_engine(f"sqlite:///{(directory / name).as_posix()}")
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    config.attributes["configure_logger"] = False
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    return engine


def seeded_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as session:
        ensure_curriculum(session)
        session.commit()
    return factory
