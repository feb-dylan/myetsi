"""Run Alembic migrations from code (startup and scripts)."""

from pathlib import Path

from alembic import command
from alembic.config import Config

BACKEND_DIR = Path(__file__).resolve().parents[2]


def upgrade_to_head() -> None:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    # Keep the app's own log setup (alembic.ini would otherwise reconfigure logging).
    config.attributes["configure_logger"] = False
    command.upgrade(config, "head")
