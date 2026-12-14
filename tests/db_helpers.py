"""Helpers for tests that need a migrated throwaway database."""

from pathlib import Path

from alembic import command
from alembic.config import Config

ROOT = Path(__file__).resolve().parents[1]


def alembic_config(url: str) -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    return config


def sqlite_url(directory: Path, name: str = "test.db") -> str:
    return f"sqlite:///{(directory / name).as_posix()}"


def migrate(directory: Path) -> str:
    url = sqlite_url(directory)
    command.upgrade(alembic_config(url), "head")
    return url
