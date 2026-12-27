"""Noillirk: highest climb in metres wins.

New puzzles come out at midnight UTC, which is 7:00 PM in New York (8:00 PM in
summer). After that the site is already on the next day's number, so those
results don't count until the next New York day.
"""

from __future__ import annotations

import re
from datetime import date

from .base import NUMBER, PuzzleAnchor, Result, Sample, parse_number
from .highscore import HighScoreGame

# "The Daily Climb" rules out the Endless and Classic modes.
_SHARE_RE = re.compile(
    rf"\A\s*Noillirk\b[^\n]*?The Daily Climb\W+No\.\s*(\d+)\s*·\s*({NUMBER})\s*m\b", re.IGNORECASE
)


class Noillirk(HighScoreGame):
    key = "noillirk"
    name = "Noillirk"
    url = "https://playdaily.org/noillirk"
    suffix = "m"
    anchor = PuzzleAnchor(number=89, day=date(2026, 12, 24))
    correction_example = "1610"

    samples = (
        Sample("Noillirk 🎈 The Daily Climb · No. 89 · 1,610m\n\n🟩🟦🟦🟥🟥🟥🟥\n\n"
               "Climb today's prompts: https://playdaily.org/noillirk", "1,610m", puzzle=89),
    )

    def parse(self, text: str) -> Result | None:
        match = _SHARE_RE.match(text)
        if match is None:
            return None
        return Result(value=parse_number(match.group(2)), puzzle=int(match.group(1)))
