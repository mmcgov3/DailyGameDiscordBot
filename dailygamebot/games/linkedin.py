"""Shared rules for LinkedIn's timed puzzles (SCR-2)."""

from __future__ import annotations

from datetime import date, time

from .base import (
    LINKEDIN,
    PACIFIC,
    Game,
    Result,
    find_puzzle_number,
    find_time_seconds,
    format_seconds,
)

NO_HINTS_PHRASE = "no hints"
HINT_PENALTY_SECONDS = 60


class LinkedInTimedGame(Game):
    """Lowest time wins. 60 seconds are added when the share text doesn't say
    "no hints". New puzzles come out at midnight Pacific (3:00 AM New York)."""

    category = LINKEDIN
    scoring_ready = True
    release_time = time(0, 0)
    release_tz = PACIFIC
    correction_example = "1:23"

    def parse(self, text: str) -> Result | None:
        first_rest = self.first_line_rest(text)
        if first_rest is None:
            return None
        seconds = find_time_seconds(text)
        if seconds is None:
            return None
        penalty = 0 if NO_HINTS_PHRASE in text.lower() else HINT_PENALTY_SECONDS
        return Result(value=seconds + penalty, puzzle=find_puzzle_number(first_rest), penalty=penalty)

    def parse_correction(self, text: str) -> Result | None:
        """The admin types the final scored time; no penalty is added."""
        seconds = find_time_seconds(text)
        return None if seconds is None else Result(value=seconds)

    def expected_puzzle(self, day: date) -> int | None:
        return self.anchored_puzzle(day)

    def format(self, result: Result) -> str:
        shown = format_seconds(result.value)
        if result.penalty:
            shown += f" (incl. +{format_seconds(result.penalty)} hints)"
        return shown

    @property
    def url(self) -> str:  # type: ignore[override]
        return f"https://www.linkedin.com/games/{self.key}/"
