"""Patches: LinkedIn timed puzzle."""

from datetime import date

from .base import PuzzleAnchor, Sample
from .linkedin import LinkedInTimedGame


class Patches(LinkedInTimedGame):
    key = "patches"
    name = "Patches"
    anchor = PuzzleAnchor(number=282, day=date(2026, 12, 24))

    # TODO: replace these best-guess samples with real share text (GAM-5).
    samples = (
        Sample("Patches #120 | 0:59\nWith no hints\nlnkd.in/patches.", '0:59', puzzle=120, real=False),
        Sample("Patches #120 | 0:59\nlnkd.in/patches.", '1:59 (incl. +1:00 hints)', puzzle=120, real=False),
        Sample("Patchesss 0:59", None, real=False),
    )
