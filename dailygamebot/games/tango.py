"""Tango: LinkedIn timed puzzle."""

from datetime import date

from .base import PuzzleAnchor, Sample
from .linkedin import LinkedInTimedGame


class Tango(LinkedInTimedGame):
    key = "tango"
    name = "Tango"
    anchor = PuzzleAnchor(number=808, day=date(2026, 12, 24))

    # TODO: replace these best-guess samples with real share text (GAM-5).
    samples = (
        Sample("Tango #374 | 1:12 and flawless\nFirst 🌗 🌗 ☀️\nWith no hints\nlnkd.in/tango.", '1:12', puzzle=374, real=False),
        Sample("Tango #374 | 1:02:05\nlnkd.in/tango.", '1:03:05 (incl. +1:00 hints)', puzzle=374, real=False),
        Sample("Tangoed all night, 1:00 am bedtime", None, real=False),
    )
