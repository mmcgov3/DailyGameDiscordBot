"""Shared rules for untimed games where the highest score wins."""

from __future__ import annotations

import re
from datetime import date

from .base import NUMBER, OTHER_DAILY, Game, Result, parse_number


class HighScoreGame(Game):
    category = OTHER_DAILY
    scoring_ready = True
    suffix = ""  # what the game writes after a score, such as "m" or "/150"

    def determine_winners(self, results: list[Result]) -> list[Result]:
        best = max((r.value for r in results), default=None)
        return [r for r in results if r.value == best]

    def expected_puzzle(self, day: date) -> int | None:
        return self.anchored_puzzle(day)

    def format(self, result: Result) -> str:
        return f"{result.value:,}{self.suffix}"

    def parse_correction(self, text: str) -> Result | None:
        """The admin types the score, with or without the suffix."""
        match = re.fullmatch(rf"\s*({NUMBER})\s*(?:{re.escape(self.suffix.strip())})?\s*", text, re.IGNORECASE)
        return Result(parse_number(match.group(1))) if match else None
