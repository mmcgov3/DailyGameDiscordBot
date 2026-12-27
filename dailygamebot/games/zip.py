"""Zip: LinkedIn timed puzzle."""

from datetime import date

from .base import PuzzleAnchor, Sample
from .linkedin import LinkedInTimedGame


class Zip(LinkedInTimedGame):
    key = "zip"
    name = "Zip"
    anchor = PuzzleAnchor(number=647, day=date(2026, 12, 24))

    # The first and last samples are real; the middle one is a best guess.
    samples = (
        Sample("Zip #262 | 0:37\nWith no hints", '0:37', puzzle=262),
        Sample("Zip #262 | 0:37 🏁\nlnkd.in/zip.", '1:37 (incl. +1:00 hints)', puzzle=262, real=False),
        Sample("Zipped through that in 0:30", None),
    )
