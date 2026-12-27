"""Sumbreak: LinkedIn timed puzzle."""

from datetime import date

from .base import PuzzleAnchor, Sample
from .linkedin import LinkedInTimedGame


class Sumbreak(LinkedInTimedGame):
    key = "sumbreak"
    name = "Sumbreak"
    anchor = PuzzleAnchor(number=37, day=date(2026, 12, 24))

    samples = (
        Sample("Sumbreak #37 | 0:33 🔢\nWith no hints & 4 backtracks\n🏅 I’m smarter than 75% of CEOs today!\n#AreYouSmarterThanaCEO\nlnkd.in/sumbreak.", '0:33', puzzle=37, real=True),
        Sample("Sumbreak #36 | 0:34 🔢\nWith no hints & no backtracks.\nlnkd.in/sumbreak.", '0:34', puzzle=36, real=True),
        Sample("Sumbreak #29 | 0:17 🔢\nWith 1 backtrack.\nlnkd.in/sumbreak.", "1:17 (incl. +1:00 hints)", puzzle=29, real=True),
    )
