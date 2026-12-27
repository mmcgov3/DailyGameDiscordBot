"""Crossclimb: LinkedIn timed puzzle."""

from datetime import date

from .base import PuzzleAnchor, Sample
from .linkedin import LinkedInTimedGame


class Crossclimb(LinkedInTimedGame):
    key = "crossclimb"
    name = "Crossclimb"
    anchor = PuzzleAnchor(number=968, day=date(2026, 12, 24))

    # TODO: replace these best-guess samples with real share text (GAM-5).
    samples = (
        Sample("Crossclimb #534 | 1:48 🪜\nWith no hints\nlnkd.in/crossclimb.", '1:48', puzzle=534, real=False),
        Sample("Crossclimb #534 | 1:48 🪜\nlnkd.in/crossclimb.", '2:48 (incl. +1:00 hints)', puzzle=534, real=False),
        Sample("Crossclimb was rough today", None, real=False),
    )
