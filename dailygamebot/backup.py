"""Nightly copies of the database file (REL-5)."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from pathlib import Path

PREFIX = "dailygamebot-"
SUFFIX = ".sqlite3"


def backup_database(source: str | Path | sqlite3.Connection, backup_dir: Path, day: date,
                    keep_days: int = 30) -> Path:
    """Copy the live database with SQLite's online backup API, then delete
    copies older than ``keep_days``. ``source`` is a path (safe from any
    thread) or an open connection."""
    backup_dir.mkdir(parents=True, exist_ok=True)
    if not isinstance(source, sqlite3.Connection):
        conn = sqlite3.connect(source)
        try:
            return backup_database(conn, backup_dir, day, keep_days)
        finally:
            conn.close()
    final = backup_dir / f"{PREFIX}{day.isoformat()}{SUFFIX}"
    temp = final.with_suffix(".tmp")
    dest = sqlite3.connect(temp)
    try:
        source.backup(dest)
        ok = dest.execute("PRAGMA integrity_check").fetchone()[0]
        if ok != "ok":
            raise RuntimeError(f"backup failed integrity check: {ok}")
    finally:
        dest.close()
    temp.replace(final)
    prune(backup_dir, day - timedelta(days=keep_days))
    return final


def prune(backup_dir: Path, older_than: date) -> list[Path]:
    removed = []
    for path in backup_dir.glob(f"{PREFIX}*{SUFFIX}"):
        try:
            stamp = date.fromisoformat(path.name[len(PREFIX):-len(SUFFIX)])
        except ValueError:
            continue
        if stamp < older_than:
            path.unlink()
            removed.append(path)
    return removed
