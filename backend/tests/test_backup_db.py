"""SQLite backups (Phase 9)."""

import sqlite3
from datetime import datetime, timedelta

import pytest

from app.core.config import Settings
from scripts import backup_db


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "myetsi.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE users (username TEXT)")
    db.execute("INSERT INTO users VALUES ('mya')")
    db.commit()
    db.close()
    return path


def rows(path):
    db = sqlite3.connect(path)
    try:
        return sorted(db.execute("SELECT username FROM users").fetchall())
    finally:
        db.close()


def test_backup_is_a_complete_copy(database, tmp_path):
    target = backup_db.backup(database, tmp_path / "backups", now=datetime(2026, 11, 20, 9, 30))
    assert target.name == "myetsi-20261120-093000.db"
    assert rows(target) == [("mya",)]
    assert not list((tmp_path / "backups").glob("*.part"))


def test_backup_while_the_server_has_the_database_open(database, tmp_path):
    live = sqlite3.connect(database)
    try:
        live.execute("INSERT INTO users VALUES ('aung')")
        live.commit()
        target = backup_db.backup(database, tmp_path / "backups")
    finally:
        live.close()
    assert rows(target) == [("aung",), ("mya",)]


def test_only_the_newest_are_kept(database, tmp_path):
    folder = tmp_path / "backups"
    start = datetime(2026, 11, 1)
    for day in range(5):
        backup_db.backup(database, folder, keep=3, now=start + timedelta(days=day))
    names = [path.name for path in backup_db.list_backups(folder)]
    assert names == [
        "myetsi-20261103-000000.db",
        "myetsi-20261104-000000.db",
        "myetsi-20261105-000000.db",
    ]


def test_missing_database(tmp_path):
    with pytest.raises(FileNotFoundError):
        backup_db.backup(tmp_path / "nothing.db", tmp_path / "backups")


def test_database_file_from_settings(tmp_path):
    db = tmp_path / "x.db"
    assert backup_db.database_file(Settings(_env_file=None, database_url=f"sqlite:///{db}")) == db
    memory = Settings(_env_file=None, database_url="sqlite:///:memory:")
    assert backup_db.database_file(memory) is None
    postgres = Settings(_env_file=None, database_url="postgresql://user@host/db")
    assert backup_db.database_file(postgres) is None
