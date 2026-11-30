"""Back up the SQLite database (student accounts, history, textbooks) - Phase 9.

    python -m scripts.backup_db              # one backup now, keep the newest 14
    python -m scripts.backup_db --keep 30
    python -m scripts.backup_db --list

Safe while the server is running: SQLite's online backup copies a consistent snapshot.
`python -m scripts.serve` makes one backup on every start.

Backups are written to backend/backups/ (git-ignored). They contain password hashes and
learning history: keep them on this laptop or an encrypted drive, never in a public place.

Restore (server stopped):  copy backups\\myetsi-YYYYMMDD-HHMMSS.db  data\\myetsi.db
"""

import argparse
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from app.core.config import BACKEND_DIR, Settings

BACKUP_DIR = BACKEND_DIR / "backups"
PREFIX = "myetsi-"
DEFAULT_KEEP = 14


def database_file(settings: Settings) -> Path | None:
    """The SQLite file behind DATABASE_URL, or None for other databases / in-memory."""
    url = settings.database_url_resolved
    if not url.startswith("sqlite:///") or ":memory:" in url:
        return None
    return Path(url[len("sqlite:///") :])


def backup(
    source: Path, backup_dir: Path = BACKUP_DIR, *, keep: int = DEFAULT_KEEP, now=None
) -> Path:
    """Copy `source` to backup_dir/myetsi-<time>.db and delete the oldest beyond `keep`."""
    if not source.is_file():
        raise FileNotFoundError(f"database not found: {source}")
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    target = backup_dir / f"{PREFIX}{stamp}.db"
    partial = target.with_suffix(".db.part")
    src = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True)
    try:
        dst = sqlite3.connect(partial)
        try:
            src.backup(dst)
        finally:
            dst.close()
    finally:
        src.close()
    # Only a complete copy gets the final name (a crash leaves just the .part file).
    partial.replace(target)
    prune(backup_dir, keep)
    return target


def list_backups(backup_dir: Path = BACKUP_DIR) -> list[Path]:
    """Backups, oldest first (the names sort by time)."""
    if not backup_dir.is_dir():
        return []
    return sorted(backup_dir.glob(f"{PREFIX}*.db"))


def prune(backup_dir: Path, keep: int) -> list[Path]:
    if keep < 1:
        return []
    old = list_backups(backup_dir)[:-keep]
    for path in old:
        path.unlink()
    return old


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--keep", type=int, default=DEFAULT_KEEP, help="backups to keep")
    parser.add_argument("--list", action="store_true", help="list backups and exit")
    args = parser.parse_args()

    if args.list:
        backups = list_backups()
        for path in backups:
            print(f"{path.name}  {path.stat().st_size / 1e6:.1f} MB")
        print(f"{len(backups)} backup(s) in {BACKUP_DIR}")
        return 0

    source = database_file(Settings())
    if source is None:
        print("DATABASE_URL is not a SQLite file; use your database's own backup tools.")
        return 1
    try:
        target = backup(source, keep=args.keep)
    except (FileNotFoundError, sqlite3.Error) as exc:
        print(f"Backup failed: {exc}")
        return 1
    print(f"Backed up to {target} ({target.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
