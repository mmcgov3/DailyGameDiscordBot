"""Wordle: fewest guesses wins; a failed puzzle (X/6) ranks below every solve (SCR-1)."""

from __future__ import annotations

import re
from datetime import date

from .base import OTHER_DAILY, Game, PuzzleAnchor, Result, Sample

FAILED = 7  # ranks below every solve, but still wins if nobody solved it

_WORDLE_RE = re.compile(
    r"^\s*(?:#\s*)?(?:(\d{1,3}(?:[,.   ]\d{3})+|\d+)\s+)?([1-6xX])\s*/\s*6\b",
)


class Wordle(Game):
    key = "wordle"
    name = "Wordle"
    category = OTHER_DAILY
    url = "https://www.nytimes.com/games/wordle/index.html"
    scoring_ready = True
    anchor = PuzzleAnchor(number=0, day=date(2021, 6, 19))
    correction_example = "3/6"

    samples = (
        Sample("Wordle 1,618 3/6\n\n⬛🟨⬛⬛⬛\n🟩⬛🟨⬛⬛\n🟩🟩🟩🟩🟩", "3/6", puzzle=1618),
        Sample("Wordle 1,618 X/6*\n\n⬛⬛⬛⬛⬛", "X/6", puzzle=1618, real=False),
        Sample("Wordle 1618 6/6", "6/6", puzzle=1618, real=False),
        Sample("wordle was hard today", None),
        Sample("Wordles are fun 3/6", None),
    )

    def parse(self, text: str) -> Result | None:
        rest = self.first_line_rest(text)
        if rest is None:
            return None
        match = _WORDLE_RE.match(rest)
        if not match:
            return None
        number, guesses = match.groups()
        puzzle = int(re.sub(r"\D", "", number)) if number else None
        value = FAILED if guesses.upper() == "X" else int(guesses)
        return Result(value=value, puzzle=puzzle)

    def expected_puzzle(self, day: date) -> int | None:
        return self.anchored_puzzle(day)

    def format(self, result: Result) -> str:
        return "X/6" if result.value >= FAILED else f"{result.value}/6"
