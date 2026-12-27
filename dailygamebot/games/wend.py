"""Wend: LinkedIn timed puzzle."""

from datetime import date

from .base import PuzzleAnchor, Sample
from .linkedin import LinkedInTimedGame


class Wend(LinkedInTimedGame):
    key = "wend"
    name = "Wend"
    anchor = PuzzleAnchor(number=199, day=date(2026, 12, 24))

    # TODO: replace these best-guess samples with real share text (GAM-5).
    samples = (
        Sample("Wend #60 | 1:05\nWith no hints\nlnkd.in/wend.", '1:05', puzzle=60, real=False),
        Sample("Wend #60 | 1:05\nlnkd.in/wend.", '2:05 (incl. +1:00 hints)', puzzle=60, real=False),
        Sample("Wendy says hi at 1:05", None, real=False),
    )
