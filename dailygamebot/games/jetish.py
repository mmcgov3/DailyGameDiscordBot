"""Jetish: highest flight in metres wins. Its share text calls the game "Plain"."""

from __future__ import annotations

import re
from datetime import date

from .base import NUMBER, PuzzleAnchor, Result, Sample, parse_number
from .highscore import HighScoreGame

_SHARE_RE = re.compile(rf"\A\s*(?:Plain|Jetish)\s+#(\d+)\s*✈\ufe0f?\s*({NUMBER})\s*m\b", re.IGNORECASE)


class Jetish(HighScoreGame):
    key = "jetish"
    name = "Jetish"
    url = "https://jetish.com/"
    suffix = " m"
    anchor = PuzzleAnchor(number=68, day=date(2026, 12, 24))
    correction_example = "5694"

    samples = (
        Sample("Plain #68 ✈️ 5,694 m\n🟨🟨🟥🎯🟧🟨🟩\nTop 9% today · 🔥 3-day streak\nCan you beat me? 👇\n"
               "https://jetish.com/c/AF9SQ5", "5,694 m", puzzle=68),
    )

    def parse(self, text: str) -> Result | None:
        match = _SHARE_RE.match(text)
        if match is None:
            return None
        return Result(value=parse_number(match.group(2)), puzzle=int(match.group(1)))
