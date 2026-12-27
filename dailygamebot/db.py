"""SQLite storage. Every result is stored so any standing can be recalculated."""

from __future__ import annotations

import json
import sqlite3
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Iterable

from .timeutil import UTC

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);

CREATE TABLE IF NOT EXISTS channels (
    channel_id INTEGER PRIMARY KEY,
    name       TEXT NOT NULL,
    scored     INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS players (
    user_id      INTEGER PRIMARY KEY,
    display_name TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS games (
    key      TEXT PRIMARY KEY,
    name     TEXT NOT NULL,
    category TEXT NOT NULL,
    url      TEXT NOT NULL DEFAULT '',
    enabled  INTEGER NOT NULL DEFAULT 1,
    weight   INTEGER NOT NULL DEFAULT 1 CHECK (weight BETWEEN 0 AND 10)
);

CREATE TABLE IF NOT EXISTS daily_draws (
    day        TEXT PRIMARY KEY,
    games      TEXT NOT NULL,           -- JSON list of game keys, in draw order
    created_at TEXT NOT NULL,
    note       TEXT                     -- e.g. 'offline' when no draw was made (REL-3)
);

CREATE TABLE IF NOT EXISTS results (
    id         INTEGER PRIMARY KEY,
    channel_id INTEGER NOT NULL,
    day        TEXT NOT NULL,
    game       TEXT NOT NULL,
    user_id    INTEGER NOT NULL,
    value      INTEGER NOT NULL,
    penalty    INTEGER NOT NULL DEFAULT 0,
    display    TEXT NOT NULL,
    puzzle     INTEGER,
    message_id INTEGER,                 -- NULL for a result entered by the admin
    text       TEXT NOT NULL,
    posted_at  TEXT NOT NULL,
    voided     INTEGER NOT NULL DEFAULT 0,
    corrected  INTEGER NOT NULL DEFAULT 0,
    UNIQUE (channel_id, day, game, user_id)
);

CREATE TABLE IF NOT EXISTS wins (
    channel_id INTEGER NOT NULL,
    day        TEXT NOT NULL,
    game       TEXT NOT NULL,
    user_id    INTEGER NOT NULL,
    PRIMARY KEY (channel_id, day, game, user_id)
);
CREATE INDEX IF NOT EXISTS wins_by_day ON wins (channel_id, day);

CREATE TABLE IF NOT EXISTS scored_days (
    channel_id INTEGER NOT NULL,
    day        TEXT NOT NULL,
    scored_at  TEXT NOT NULL,
    PRIMARY KEY (channel_id, day)
);

-- What has already been posted, so a restart never posts twice (SEL-5).
CREATE TABLE IF NOT EXISTS posts (
    day        TEXT NOT NULL,
    channel_id INTEGER NOT NULL,
    kind       TEXT NOT NULL,           -- draw | day | week | month | year
    posted_at  TEXT NOT NULL,
    PRIMARY KEY (day, channel_id, kind)
);

-- Games posts to pin or unpin (RPT-7). A row goes away once its post is unpinned.
CREATE TABLE IF NOT EXISTS pins (
    day        TEXT NOT NULL,
    channel_id INTEGER NOT NULL,
    message_id INTEGER NOT NULL,
    pinned     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, channel_id)
);

CREATE TABLE IF NOT EXISTS change_log (
    id        INTEGER PRIMARY KEY,
    at        TEXT NOT NULL,
    admin_id  INTEGER NOT NULL,
    action    TEXT NOT NULL,
    target    TEXT NOT NULL,
    old_value TEXT,
    new_value TEXT
);
CREATE TRIGGER IF NOT EXISTS change_log_no_update BEFORE UPDATE ON change_log
BEGIN SELECT RAISE(ABORT, 'change_log is append-only'); END;
CREATE TRIGGER IF NOT EXISTS change_log_no_delete BEFORE DELETE ON change_log
BEGIN SELECT RAISE(ABORT, 'change_log is append-only'); END;
"""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class StoredResult:
    id: int
    channel_id: int
    day: date
    game: str
    user_id: int
    value: int
    penalty: int
    display: str
    puzzle: int | None
    message_id: int | None
    text: str
    posted_at: str
    voided: bool
    corrected: bool

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "StoredResult":
        return cls(
            id=row["id"],
            channel_id=row["channel_id"],
            day=date.fromisoformat(row["day"]),
            game=row["game"],
            user_id=row["user_id"],
            value=row["value"],
            penalty=row["penalty"],
            display=row["display"],
            puzzle=row["puzzle"],
            message_id=row["message_id"],
            text=row["text"],
            posted_at=row["posted_at"],
            voided=bool(row["voided"]),
            corrected=bool(row["corrected"]),
        )


class Database:
    def __init__(self, path: str | Path):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def tx(self):
        """``with db.tx():`` runs the block in one transaction."""
        return _Transaction(self.conn)

    # ---- meta ----------------------------------------------------------------

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
        return default if row is None else row["value"]

    def set_meta(self, key: str, value: str | None) -> None:
        self.conn.execute(
            "INSERT INTO meta (key, value) VALUES (?, ?) "
            "ON CONFLICT (key) DO UPDATE SET value = excluded.value",
            (key, value),
        )

    # ---- channels & players ------------------------------------------------

    def upsert_channel(self, channel_id: int, name: str, scored: bool = True) -> None:
        self.conn.execute(
            "INSERT INTO channels (channel_id, name, scored) VALUES (?, ?, ?) "
            "ON CONFLICT (channel_id) DO UPDATE SET name = excluded.name, scored = excluded.scored",
            (channel_id, name, int(scored)),
        )

    def upsert_player(self, user_id: int, display_name: str) -> None:
        self.conn.execute(
            "INSERT INTO players (user_id, display_name, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT (user_id) DO UPDATE SET display_name = excluded.display_name, "
            "updated_at = excluded.updated_at WHERE players.display_name != excluded.display_name",
            (user_id, display_name, _now()),
        )

    def player_names(self) -> dict[int, str]:
        return {r["user_id"]: r["display_name"] for r in self.conn.execute("SELECT * FROM players")}

    def player_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM players").fetchone()[0]

    # ---- games ---------------------------------------------------------------

    def sync_games(self, games: Iterable) -> None:
        """Add catalog games that aren't in the table yet, and refresh their
        name, category and link. Weights and on/off are left alone."""
        with self.tx():
            for g in games:
                self.conn.execute(
                    "INSERT INTO games (key, name, category, url) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (key) DO UPDATE SET name = excluded.name, "
                    "category = excluded.category, url = excluded.url",
                    (g.key, g.name, g.category, g.url),
                )

    def game_settings(self) -> dict[str, tuple[bool, int]]:
        return {
            r["key"]: (bool(r["enabled"]), r["weight"])
            for r in self.conn.execute("SELECT key, enabled, weight FROM games")
        }

    def set_weight(self, key: str, weight: int) -> None:
        self.conn.execute("UPDATE games SET weight = ? WHERE key = ?", (weight, key))

    def set_enabled(self, key: str, enabled: bool) -> None:
        self.conn.execute("UPDATE games SET enabled = ? WHERE key = ?", (int(enabled), key))

    # ---- draws ---------------------------------------------------------------

    def get_draw(self, day: date) -> list[str] | None:
        row = self.conn.execute("SELECT games FROM daily_draws WHERE day = ?", (day.isoformat(),)).fetchone()
        return None if row is None else json.loads(row["games"])

    def get_draw_note(self, day: date) -> str | None:
        row = self.conn.execute("SELECT note FROM daily_draws WHERE day = ?", (day.isoformat(),)).fetchone()
        return None if row is None else row["note"]

    def create_draw(self, day: date, games: list[str], note: str | None = None) -> list[str]:
        """Save a draw unless one already exists; return the stored draw."""
        self.conn.execute(
            "INSERT OR IGNORE INTO daily_draws (day, games, created_at, note) VALUES (?, ?, ?, ?)",
            (day.isoformat(), json.dumps(games), _now(), note),
        )
        return self.get_draw(day) or []

    def draws_before(self, day: date) -> dict[date, list[str]]:
        rows = self.conn.execute(
            "SELECT day, games FROM daily_draws WHERE day < ? ORDER BY day", (day.isoformat(),)
        )
        return {date.fromisoformat(r["day"]): json.loads(r["games"]) for r in rows}

    # ---- results -------------------------------------------------------------

    def insert_result(
        self,
        *,
        channel_id: int,
        day: date,
        game: str,
        user_id: int,
        value: int,
        penalty: int,
        display: str,
        puzzle: int | None,
        message_id: int | None,
        text: str,
        posted_at: str,
    ) -> tuple[str, int | None]:
        """Store a result if it's the player's first for that game, day and
        channel (INT-5). Returns ('inserted', None), ('replaced', old_message_id)
        when an earlier message turns up after a later one was stored, or
        ('ignored', None)."""
        with self.tx():
            existing = self.get_result(channel_id, day, game, user_id)
            if existing is None:
                self.conn.execute(
                    "INSERT INTO results (channel_id, day, game, user_id, value, penalty, display, "
                    "puzzle, message_id, text, posted_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (channel_id, day.isoformat(), game, user_id, value, penalty, display,
                     puzzle, message_id, text, posted_at),
                )
                return "inserted", None
            earlier = (
                message_id is not None
                and existing.message_id is not None
                and message_id < existing.message_id
                and not existing.corrected
                and not existing.voided
            )
            if not earlier:
                return "ignored", None
            self.conn.execute(
                "UPDATE results SET value = ?, penalty = ?, display = ?, puzzle = ?, message_id = ?, "
                "text = ?, posted_at = ? WHERE id = ?",
                (value, penalty, display, puzzle, message_id, text, posted_at, existing.id),
            )
            return "replaced", existing.message_id

    def get_result(self, channel_id: int, day: date, game: str, user_id: int) -> StoredResult | None:
        row = self.conn.execute(
            "SELECT * FROM results WHERE channel_id = ? AND day = ? AND game = ? AND user_id = ?",
            (channel_id, day.isoformat(), game, user_id),
        ).fetchone()
        return None if row is None else StoredResult.from_row(row)

    def results_for_day(self, channel_id: int, day: date, include_voided: bool = False) -> list[StoredResult]:
        sql = "SELECT * FROM results WHERE channel_id = ? AND day = ?"
        if not include_voided:
            sql += " AND voided = 0"
        rows = self.conn.execute(sql + " ORDER BY id", (channel_id, day.isoformat()))
        return [StoredResult.from_row(r) for r in rows]

    def correct_result(self, result_id: int, value: int, penalty: int, display: str, puzzle: int | None) -> None:
        self.conn.execute(
            "UPDATE results SET value = ?, penalty = ?, display = ?, puzzle = ?, voided = 0, corrected = 1 "
            "WHERE id = ?",
            (value, penalty, display, puzzle, result_id),
        )

    def void_result(self, result_id: int) -> None:
        self.conn.execute("UPDATE results SET voided = 1, corrected = 1 WHERE id = ?", (result_id,))

    def admin_result(self, *, channel_id: int, day: date, game: str, user_id: int, value: int,
                     penalty: int, display: str, puzzle: int | None) -> None:
        self.conn.execute(
            "INSERT INTO results (channel_id, day, game, user_id, value, penalty, display, puzzle, "
            "message_id, text, posted_at, corrected) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, 1)",
            (channel_id, day.isoformat(), game, user_id, value, penalty, display, puzzle,
             "(entered by admin)", _now()),
        )

    # ---- wins ----------------------------------------------------------------

    def replace_wins(self, channel_id: int, day: date, winners: dict[str, list[int]]) -> None:
        """Replace a day's wins and mark it scored (SCR-5)."""
        with self.tx():
            self.conn.execute("DELETE FROM wins WHERE channel_id = ? AND day = ?", (channel_id, day.isoformat()))
            self.conn.executemany(
                "INSERT INTO wins (channel_id, day, game, user_id) VALUES (?, ?, ?, ?)",
                [(channel_id, day.isoformat(), g, u) for g, users in winners.items() for u in users],
            )
            self.conn.execute(
                "INSERT INTO scored_days (channel_id, day, scored_at) VALUES (?, ?, ?) "
                "ON CONFLICT (channel_id, day) DO UPDATE SET scored_at = excluded.scored_at",
                (channel_id, day.isoformat(), _now()),
            )

    def wins_for_day(self, channel_id: int, day: date) -> dict[str, list[int]]:
        out: dict[str, list[int]] = defaultdict(list)
        rows = self.conn.execute(
            "SELECT game, user_id FROM wins WHERE channel_id = ? AND day = ? ORDER BY game, user_id",
            (channel_id, day.isoformat()),
        )
        for r in rows:
            out[r["game"]].append(r["user_id"])
        return dict(out)

    def win_counts(self, channel_id: int, start: date | None, end: date,
                   games: list[str] | None = None) -> dict[int, dict[str, int]]:
        """{user_id: {game: wins}} for days in [start, end]."""
        sql = "SELECT user_id, game, COUNT(*) AS n FROM wins WHERE channel_id = ? AND day <= ?"
        params: list = [channel_id, end.isoformat()]
        if start is not None:
            sql += " AND day >= ?"
            params.append(start.isoformat())
        if games is not None:
            sql += f" AND game IN ({','.join('?' * len(games))})"
            params.extend(games)
        out: dict[int, dict[str, int]] = defaultdict(dict)
        for r in self.conn.execute(sql + " GROUP BY user_id, game", params):
            out[r["user_id"]][r["game"]] = r["n"]
        return dict(out)

    def is_scored(self, channel_id: int, day: date) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM scored_days WHERE channel_id = ? AND day = ?", (channel_id, day.isoformat())
        ).fetchone() is not None

    def last_scored_day(self) -> date | None:
        row = self.conn.execute("SELECT MAX(day) AS d FROM scored_days").fetchone()
        return None if row["d"] is None else date.fromisoformat(row["d"])

    # ---- posts ---------------------------------------------------------------

    def was_posted(self, day: date, channel_id: int, kind: str) -> bool:
        return self.conn.execute(
            "SELECT 1 FROM posts WHERE day = ? AND channel_id = ? AND kind = ?",
            (day.isoformat(), channel_id, kind),
        ).fetchone() is not None

    def mark_posted(self, day: date, channel_id: int, kind: str) -> None:
        self.conn.execute(
            "INSERT OR IGNORE INTO posts (day, channel_id, kind, posted_at) VALUES (?, ?, ?, ?)",
            (day.isoformat(), channel_id, kind, _now()),
        )

    # ---- pins ----------------------------------------------------------------

    def add_pin(self, day: date, channel_id: int, message_id: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO pins (day, channel_id, message_id) VALUES (?, ?, ?)",
            (day.isoformat(), channel_id, message_id),
        )

    def pins(self) -> list[tuple[date, int, int, bool]]:
        """[(day, channel_id, message_id, pinned)], oldest first."""
        rows = self.conn.execute("SELECT * FROM pins ORDER BY day, channel_id").fetchall()
        return [(date.fromisoformat(r["day"]), r["channel_id"], r["message_id"], bool(r["pinned"])) for r in rows]

    def mark_pinned(self, day: date, channel_id: int) -> None:
        self.conn.execute("UPDATE pins SET pinned = 1 WHERE day = ? AND channel_id = ?",
                          (day.isoformat(), channel_id))

    def remove_pin(self, day: date, channel_id: int) -> None:
        self.conn.execute("DELETE FROM pins WHERE day = ? AND channel_id = ?", (day.isoformat(), channel_id))

    # ---- change log ----------------------------------------------------------

    def log_change(self, admin_id: int, action: str, target: str, old, new) -> None:
        self.conn.execute(
            "INSERT INTO change_log (at, admin_id, action, target, old_value, new_value) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (_now(), admin_id, action, target,
             None if old is None else str(old), None if new is None else str(new)),
        )

    # ---- popularity ----------------------------------------------------------

    def players_per_drawn_day(self, channel_id: int, before: date) -> dict[str, tuple[int, int]]:
        """{game: (days drawn, total players across those days)} for days before ``before``."""
        out: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        counts = {
            (r["day"], r["game"]): r["n"]
            for r in self.conn.execute(
                "SELECT day, game, COUNT(*) AS n FROM results WHERE channel_id = ? AND voided = 0 "
                "GROUP BY day, game",
                (channel_id,),
            )
        }
        for day, games in self.draws_before(before).items():
            for g in games:
                out[g][0] += 1
                out[g][1] += counts.get((day.isoformat(), g), 0)
        return {g: (v[0], v[1]) for g, v in out.items()}

    # ---- test copy -----------------------------------------------------------

    def wipe(self) -> None:
        """Delete all play data (test copy only). Game settings are kept."""
        with self.tx():
            for table in ("results", "wins", "scored_days", "posts", "pins", "daily_draws", "players"):
                self.conn.execute(f"DELETE FROM {table}")
            self.conn.execute("DELETE FROM meta WHERE key != 'clock_segments'")


class _Transaction:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.outer = False

    def __enter__(self):
        self.outer = not self.conn.in_transaction
        if self.outer:
            self.conn.execute("BEGIN")
        return self.conn

    def __exit__(self, exc_type, exc, tb):
        if self.outer:
            self.conn.execute("ROLLBACK" if exc_type else "COMMIT")
        return False
