"""Maintenance commands, run inside the container:

    python -m dailygamebot.tools summary [DB]     all-time standings per channel
    python -m dailygamebot.tools check [DB]       integrity check
    python -m dailygamebot.tools selftest         run every game's sample share texts

Compare ``summary`` on the live database and on a backup to check a restore (REL-5).
"""

from __future__ import annotations

import os
import sqlite3
import sys
from datetime import date

from .db import Database
from .games import load_games
from .scoring import standings


def summary(path: str) -> None:
    db = Database(path)
    names = db.player_names()
    channels = db.conn.execute("SELECT channel_id, name FROM channels ORDER BY name").fetchall()
    print(f"database: {path}")
    print(f"last scored day: {db.last_scored_day()}")
    for ch in channels:
        rows = standings(db.win_counts(ch["channel_id"], None, date.max))
        print(f"\n#{ch['name']} ({ch['channel_id']})")
        for r in rows:
            print(f"  {names.get(r.user_id, r.user_id)}: {r.total}  {dict(sorted(r.by_game.items()))}")
        if not rows:
            print("  (no wins)")


def check(path: str) -> int:
    result = sqlite3.connect(path).execute("PRAGMA integrity_check").fetchone()[0]
    print(result)
    return 0 if result == "ok" else 1


def selftest() -> int:
    failed = 0
    for game in load_games().values():
        if not game.scoring_ready:
            print(f"{game.name:<12} coming soon")
            continue
        problems = game.self_test()
        guesses = sum(1 for s in game.samples if not s.real)
        note = f" ({guesses} best-guess sample(s) to replace)" if guesses else ""
        print(f"{game.name:<12} {'FAIL ' + '; '.join(problems) if problems else 'ok'}{note}")
        failed += bool(problems)
    return 1 if failed else 0


def main(argv: list[str]) -> int:
    default_db = os.environ.get("DATABASE_PATH", "/data/dailygamebot.sqlite3")
    if not argv:
        print(__doc__)
        return 2
    command, rest = argv[0], argv[1:]
    path = rest[0] if rest else default_db
    if command == "summary":
        summary(path)
        return 0
    if command == "check":
        return check(path)
    if command == "selftest":
        return selftest()
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
