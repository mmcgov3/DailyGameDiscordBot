"""freehand.fun: highest combined score out of 150 wins.

The site has two daily modes. Only Classic counts; Chaos is a harder version.
"""

from __future__ import annotations

import re
from datetime import date

from .base import PuzzleAnchor, Result, Sample
from .highscore import HighScoreGame

_HEAD_RE = re.compile(
    r"\A\s*<?(?:https?://)?(?:www\.)?freehand\.fun/?>?\s+No\.\s*(\d+)\b([^\n]*)", re.IGNORECASE
)
_SCORE_RE = re.compile(r"(?<![\d.,/])(\d{1,3})\s*/\s*150\b")


class FreehandFun(HighScoreGame):
    key = "freehandfun"
    name = "freehand.fun"
    url = "https://freehand.fun/"
    suffix = "/150"
    anchor = PuzzleAnchor(number=358, day=date(2026, 12, 24))
    correction_example = "106/150"

    samples = (
        Sample("https://freehand.fun No.358 · Classic · 3 day streak 🔥\n106/150 · Top 31% today\n"
               "— Zealous Lapwing 4448", "106/150", puzzle=358),
    )

    def parse(self, text: str) -> Result | None:
        head = _HEAD_RE.match(text)
        if head is None or not re.search(r"\bclassic\b", head.group(2), re.IGNORECASE):
            return None
        score = _SCORE_RE.search(text, head.end(1))
        if score is None or int(score.group(1)) > 150:
            return None
        return Result(value=int(score.group(1)), puzzle=int(head.group(1)))

    def parse_correction(self, text: str) -> Result | None:
        result = super().parse_correction(text)
        return None if result is None or result.value > 150 else result
