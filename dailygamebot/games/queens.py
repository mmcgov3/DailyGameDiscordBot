"""Queens: LinkedIn timed puzzle."""

from datetime import date

from .base import PuzzleAnchor, Sample
from .linkedin import LinkedInTimedGame


class Queens(LinkedInTimedGame):
    key = "queens"
    name = "Queens"
    anchor = PuzzleAnchor(number=968, day=date(2026, 12, 24))

    # TODO: replace these best-guess samples with real share text (GAM-5).
    samples = (
        Sample("Queens #534 | 2:05\nFirst 👑s: 🟦 🟨 🟥\nWith no hints\nlnkd.in/queens.", '2:05', puzzle=534, real=False),
        Sample("Queens #534 | 2:05\nFirst 👑s: 🟦 🟨 🟥\nlnkd.in/queens.", '3:05 (incl. +1:00 hints)', puzzle=534, real=False),
        Sample("Queensland trip at 1:00", None, real=False),
    )
