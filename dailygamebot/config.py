"""Settings read from the environment (.env), so tokens and IDs stay out of git (HST-4)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path


class ConfigError(Exception):
    pass


@dataclass(frozen=True)
class Config:
    token: str
    guild_id: int
    admin_user_id: int
    scored_channels: list[tuple[str, int]]  # (label, channel id)
    alert_channel_id: int | None
    first_day: date | None
    database_path: Path
    backup_dir: Path
    backup_keep_days: int
    log_dir: Path
    test_mode: bool

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "Config":
        env = dict(os.environ if env is None else env)

        def need(name: str) -> str:
            value = env.get(name, "").strip()
            if not value:
                raise ConfigError(f"{name} is not set")
            return value

        def need_int(name: str) -> int:
            value = need(name)
            if not value.isdigit():
                raise ConfigError(f"{name} must be a numeric Discord ID, got {value!r}")
            return int(value)

        channels = []
        for item in need("SCORED_CHANNELS").split(","):
            item = item.strip()
            if not item:
                continue
            label, sep, cid = item.rpartition(":")
            if not sep or not cid.strip().isdigit() or not label.strip():
                raise ConfigError(f"SCORED_CHANNELS entry {item!r} should look like 'private:1234567890'")
            channels.append((label.strip(), int(cid)))
        if not channels:
            raise ConfigError("SCORED_CHANNELS lists no channels")

        alert = env.get("ALERT_CHANNEL_ID", "").strip()
        first = env.get("FIRST_DAY", "").strip()
        data_dir = Path(env.get("DATA_DIR", "/data"))
        return cls(
            token=need("DISCORD_TOKEN"),
            guild_id=need_int("GUILD_ID"),
            admin_user_id=need_int("ADMIN_USER_ID"),
            scored_channels=channels,
            alert_channel_id=int(alert) if alert.isdigit() else None,
            first_day=date.fromisoformat(first) if first else None,
            database_path=Path(env.get("DATABASE_PATH", data_dir / "dailygamebot.sqlite3")),
            backup_dir=Path(env.get("BACKUP_DIR", data_dir / "backups")),
            backup_keep_days=int(env.get("BACKUP_KEEP_DAYS", "30")),
            log_dir=Path(env.get("LOG_DIR", data_dir / "logs")),
            test_mode=env.get("TEST_MODE", "").strip().lower() in ("1", "true", "yes"),
        )
