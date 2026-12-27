"""Krillion: highest score wins.

The site also has archive (⟲), endless (∞) and shuffle modes. Their share texts
have something between "Krillion" and "#", so they don't match.
"""

from __future__ import annotations

import re
from datetime import date

from .base import NUMBER, PuzzleAnchor, Result, Sample, parse_number
from .highscore import HighScoreGame

# The score follows the shrimp, on the same line or the next one.
_SHARE_RE = re.compile(rf"\A\s*Krillion\s+#(\d+)\s*🦐\s*({NUMBER})(?!\S)", re.IGNORECASE)


class Krillion(HighScoreGame):
    key = "krillion"
    name = "Krillion"
    url = "https://krillion.io/"
    anchor = PuzzleAnchor(number=162, day=date(2026, 12, 24))
    correction_example = "380"

    samples = (
        Sample("Krillion #162 🦐\n380\n\n🦑🐟🐟🏮🐟🦑🏮", "380", puzzle=162),
    )

    def parse(self, text: str) -> Result | None:
        match = _SHARE_RE.match(text)
        if match is None:
            return None
        return Result(value=parse_number(match.group(2)), puzzle=int(match.group(1)))
