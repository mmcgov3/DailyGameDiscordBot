"""Start the bot: ``python -m dailygamebot``."""

from __future__ import annotations

import logging
import sys
from .config import Config, ConfigError
from .db import Database
from .discord_bot import DailyGameBot
from .games import load_games
from .logging_setup import setup_logging
from .timeutil import Clock


def main() -> int:
    try:
        cfg = Config.from_env()
    except ConfigError as exc:
        print(f"Configuration error: {exc}. See .env.example.", file=sys.stderr)
        return 2
    setup_logging(cfg.log_dir, secrets=[cfg.token])
    log = logging.getLogger("dailygamebot")

    games = load_games()
    db = Database(cfg.database_path)
    clock = Clock()
    if cfg.test_mode:
        clock.load_json(db.get_meta("clock_segments"))  # keep the simulated time across restarts
    log.info("starting (test mode: %s, database: %s)", cfg.test_mode, cfg.database_path)

    bot = DailyGameBot(cfg, db, games, clock)
    bot.run(cfg.token, log_handler=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
