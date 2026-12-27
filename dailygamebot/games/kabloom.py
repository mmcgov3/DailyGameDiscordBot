"""Kabloom: most questions out of 8 wins, and the lower time breaks a tie.

Both parts are packed into the one stored number, lower being better:
questions missed x 10,000, plus seconds. A result without a time ranks below
any time with the same number of questions.
"""

from __future__ import annotations

import re
from datetime import date

from .base import OTHER_DAILY, Game, PuzzleAnchor, Result, Sample, format_seconds

QUESTIONS = 8
STEP = 10_000
NO_TIME = STEP - 1

_HEAD_RE = re.compile(r"\A\s*Kabloom\s+#(\d+)\b([^\n]*)", re.IGNORECASE)
_SCORE_RE = re.compile(r"(?<![\d/])([0-8])\s*/\s*8(?![\d/])")
_TIME_LINE_RE = re.compile(r"^\s*⏱[^\n]*?\bin\s+(\d{1,3}):([0-5]\d)\b", re.MULTILINE)
_CORRECTION_RE = re.compile(r"\s*([0-8])\s*/\s*8(?:\s+(?:in\s+)?(\d{1,3}):([0-5]\d))?\s*", re.IGNORECASE)


def _pack(correct: str, minutes: str | None, seconds: str | None, puzzle: int | None = None) -> Result:
    time = NO_TIME if minutes is None else min(int(minutes) * 60 + int(seconds), NO_TIME - 1)
    return Result(value=(QUESTIONS - int(correct)) * STEP + time, puzzle=puzzle)


class Kabloom(Game):
    key = "kabloom"
    name = "Kabloom"
    category = OTHER_DAILY
    url = "https://kabloom.io/"
    scoring_ready = True
    anchor = PuzzleAnchor(number=60, day=date(2026, 12, 24))
    correction_example = "8/8 1:08"

    samples = (
        Sample("Kabloom #60 · TV shows 🌋 8/8 · Golden Summit\n⭐⭐🧗🧗🧗⭐🧗🧗👑\n⏱️ Top in 1:08 · faster than 45%\n"
               "Not one answer wasted. Only 47% reached the top.\nhttps://kabloom.io/b/60-8",
               "8/8 in 1:08", puzzle=60),
        # Built from the site's own share code, not copied from a real post.
        Sample("Kabloom #60 · TV shows 🌋 5/8\n🧗🧗🧗🧗🧗🌋☁️☁️\nOut at Q6.\nhttps://kabloom.io/b/60-5",
               "5/8", puzzle=60, real=False),
    )

    def parse(self, text: str) -> Result | None:
        head = _HEAD_RE.match(text)
        if head is None:
            return None
        scores = _SCORE_RE.findall(head.group(2))
        if not scores:
            return None
        time = _TIME_LINE_RE.search(text)
        # The score comes after the topic, so take the last match on the line.
        return _pack(scores[-1], *(time.groups() if time else (None, None)), puzzle=int(head.group(1)))

    def parse_correction(self, text: str) -> Result | None:
        match = _CORRECTION_RE.fullmatch(text)
        return None if match is None else _pack(*match.groups())

    def expected_puzzle(self, day: date) -> int | None:
        return self.anchored_puzzle(day)

    def format(self, result: Result) -> str:
        missed, time = divmod(result.value, STEP)
        shown = f"{QUESTIONS - missed}/{QUESTIONS}"
        return shown if time == NO_TIME else f"{shown} in {format_seconds(time)}"
