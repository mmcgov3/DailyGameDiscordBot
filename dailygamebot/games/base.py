"""The abstract game interface every game module extends (GAM-1, GAM-2)."""

from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, time
from zoneinfo import ZoneInfo

NEW_YORK = ZoneInfo("America/New_York")
PACIFIC = ZoneInfo("America/Los_Angeles")

LINKEDIN = "LinkedIn"
OTHER_DAILY = "Other daily"
CATEGORIES = (LINKEDIN, OTHER_DAILY)


@dataclass(frozen=True)
class Result:
    """One parsed share text. Lower ``value`` is better unless a game overrides
    ``determine_winners``."""

    value: int
    puzzle: int | None = None
    penalty: int = 0


@dataclass(frozen=True)
class Sample:
    """A share text a game must handle correctly before it can be drawn (GAM-5).

    ``display`` is what ``format(parse(text))`` must return, or None when the
    text must be rejected. ``real`` marks text copied from the actual game, as
    opposed to a best guess that still needs replacing.
    """

    text: str
    display: str | None
    puzzle: int | None = None
    real: bool = True


@dataclass(frozen=True)
class PuzzleAnchor:
    """One known puzzle number and the date it was released for."""

    number: int
    day: date


class Game(ABC):
    key: str
    name: str
    category: str
    url: str = ""
    scoring_ready: bool = False

    # When a new puzzle comes out, used when there's no puzzle number to check.
    release_time: time = time(0, 0)
    release_tz: ZoneInfo = NEW_YORK

    # One known puzzle number and its date, set in each game's module.
    anchor: PuzzleAnchor | None = None

    samples: tuple[Sample, ...] = ()

    # ---- required by every game -------------------------------------------

    @abstractmethod
    def parse(self, text: str) -> Result | None:
        """Return the result in a share text, or None if there isn't one."""

    @abstractmethod
    def expected_puzzle(self, day: date) -> int | None:
        """Return the puzzle number for a date, or None if unnumbered."""

    @abstractmethod
    def format(self, result: Result) -> str:
        """Return the result as players expect to see it, such as 3/6."""

    # ---- shared behaviour ---------------------------------------------------

    def determine_winners(self, results: list[Result]) -> list[Result]:
        """Return every result tied for best. Lower is better by default."""
        best = min((r.value for r in results), default=None)
        return [r for r in results if r.value == best]

    def parse_correction(self, text: str) -> Result | None:
        """Parse a score typed by the admin in /admin correct, such as ``3/6``."""
        return self.parse(f"{self.name} {text}")

    correction_example: str = ""

    def first_line_rest(self, text: str) -> str | None:
        """If the first non-blank line starts with this game's name as a whole
        word, return the remainder of that line; otherwise None (INT-2)."""
        for line in text.splitlines():
            if line.strip():
                match = re.match(rf"\s*{re.escape(self.name)}\b(.*)$", line, re.IGNORECASE)
                return match.group(1) if match else None
        return None

    def anchored_puzzle(self, day: date) -> int | None:
        if self.anchor is None:
            return None
        return self.anchor.number + (day - self.anchor.day).days

    def release_moment(self, day: date) -> datetime:
        return datetime.combine(day, self.release_time, tzinfo=self.release_tz)

    def is_current(self, result: Result, day: date, posted_at: datetime) -> bool:
        """INT-7: is this result for the puzzle of ``day``?

        With a puzzle number and a known anchor, the numbers must match.
        Otherwise the post must come after the day's puzzle was released.
        """
        expected = self.expected_puzzle(day)
        if expected is not None and result.puzzle is not None:
            return result.puzzle == expected
        return posted_at >= self.release_moment(day)

    def self_test(self) -> list[str]:
        """Run the game's samples and return a description of each failure."""
        if not self.samples:
            return ["no sample share texts"]
        failures = []
        for sample in self.samples:
            try:
                result = self.parse(sample.text)
                shown = None if result is None else self.format(result)
            except Exception as exc:  # noqa: BLE001 - report, don't crash
                failures.append(f"{sample.text!r} raised {exc!r}")
                continue
            if shown != sample.display:
                failures.append(f"{sample.text!r} gave {shown!r}, expected {sample.display!r}")
            elif result is not None and sample.puzzle is not None and result.puzzle != sample.puzzle:
                failures.append(f"{sample.text!r} gave puzzle {result.puzzle}, expected {sample.puzzle}")
        return failures

    def __repr__(self) -> str:
        return f"<Game {self.key}>"


class PlaceholderGame(Game):
    """A game whose rules haven't been agreed yet (GAM-4). It loads, shows in
    /games as coming soon, and can never be drawn."""

    scoring_ready = False

    def parse(self, text: str) -> Result | None:
        return None

    def expected_puzzle(self, day: date) -> int | None:
        return None

    def format(self, result: Result) -> str:
        return str(result.value)


# ---- helpers shared by timed games ------------------------------------------

_TIME_RE = re.compile(r"(?<![\d:])(?:(\d{1,2}):)?(\d{1,3}):([0-5]\d)(?![\d:])")
NUMBER = r"\d{1,3}(?:[,.\u00a0\u202f ]\d{3})+(?!\d)|\d+"  # 1610, 1,610, 1.610 or 1 610
_PUZZLE_RE = re.compile(r"#\s*(\d[\d,]*)")


def find_time_seconds(text: str) -> int | None:
    """Return the first M:SS or H:MM:SS time in ``text`` as seconds."""
    match = _TIME_RE.search(text)
    if not match:
        return None
    hours, minutes, seconds = match.groups()
    total = int(minutes) * 60 + int(seconds)
    if hours is not None:
        if int(minutes) >= 60:
            return None
        total += int(hours) * 3600
    return total


def parse_number(text: str) -> int:
    """Read a number matched by ``NUMBER``, ignoring thousands separators."""
    return int(re.sub(r"\D", "", text))


def find_puzzle_number(text: str) -> int | None:
    match = _PUZZLE_RE.search(text)
    return int(match.group(1).replace(",", "")) if match else None


def format_seconds(seconds: int) -> str:
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"
