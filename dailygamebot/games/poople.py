"""Poople: fewest steps wins, and each hint adds a step.

"9/6 (2 hints)" is 9 steps, a shortest path of 6 (it changes daily) and 2 hints.
"""

from __future__ import annotations

import re
from datetime import date

from .base import OTHER_DAILY, Game, PuzzleAnchor, Result, Sample

_SCORE = r"(\d+)\s*/\s*\d+(?:\s*\((\d+)\s+hints?\))?"
_SHARE_RE = re.compile(rf"\A\s*Poople\s+#(\d+)\s+{_SCORE}", re.IGNORECASE)
_CORRECTION_RE = re.compile(rf"\s*{_SCORE}\s*", re.IGNORECASE)


def _result(steps: str, hints: str | None, puzzle: str | None = None) -> Result:
    penalty = int(hints or 0)
    return Result(value=int(steps) + penalty, puzzle=int(puzzle) if puzzle else None, penalty=penalty)


class Poople(Game):
    key = "poople"
    name = "Poople"
    category = OTHER_DAILY
    url = "https://poople.io/"
    scoring_ready = True
    anchor = PuzzleAnchor(number=497, day=date(2026, 12, 24))
    correction_example = "9"

    samples = (
        Sample("Poople #497 9/6\n⬜⬜⬜⬜\n⬜⬜⬜⬜\n🟫⬜⬜⬜\n🟫⬜⬜⬜\n⬜⬜⬜⬜\n⬜🟫⬜⬜\n⬜🟫⬜⬜\n⬜🟫🟫⬜\n"
               "🟫🟫🟫⬜\n🟫🟫🟫🟫\n\nhttps://poople.io/", "9 steps", puzzle=497),
        # Built from the site's own share code, not copied from a real post.
        Sample("Poople #497 9/6 (2 hints)\n⬜⬜⬜⬜", "11 steps (incl. +2 hints)", puzzle=497, real=False),
    )

    def parse(self, text: str) -> Result | None:
        match = _SHARE_RE.match(text)
        return None if match is None else _result(match.group(2), match.group(3), match.group(1))

    def parse_correction(self, text: str) -> Result | None:
        """The admin types the final score, or the score as shared (``9/6 (2 hints)``)."""
        if text.strip().isdecimal():
            return Result(int(text))
        match = _CORRECTION_RE.fullmatch(text)
        return None if match is None else _result(*match.groups())

    def expected_puzzle(self, day: date) -> int | None:
        return self.anchored_puzzle(day)

    def format(self, result: Result) -> str:
        shown = f"{result.value} step{'' if result.value == 1 else 's'}"
        if result.penalty:
            shown += f" (incl. +{result.penalty} hint{'' if result.penalty == 1 else 's'})"
        return shown
