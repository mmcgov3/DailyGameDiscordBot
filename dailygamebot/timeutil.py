"""New York days, periods, and a clock the test copy can shift (REL-4, HST-6)."""

from __future__ import annotations

import calendar
import json
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
UTC = timezone.utc
DRAW_AT = time(6)  # New York time; the day's five games are drawn and posted then

PERIODS = ("day", "week", "month", "year", "all")


class Clock:
    """Real time plus an offset. Production keeps the offset at zero; the test
    copy shifts it with /simulate (HST-6).

    Every offset change is remembered as a segment starting at the real time it
    was made, so a message keeps the simulated time it was posted at even after
    the clock jumps again, and history rereads still find it."""

    MAX_SEGMENTS = 500

    def __init__(self, offset: timedelta = timedelta(0), real_now=None):
        self._real_now = real_now or (lambda: datetime.now(UTC))
        self.segments: list[tuple[datetime, timedelta]] = [(_EPOCH, offset)]

    @property
    def offset(self) -> timedelta:
        return self.segments[-1][1]

    def set_offset(self, offset: timedelta) -> None:
        now = self._real_now()
        self.segments = [seg for seg in self.segments if seg[0] < now] or [(_EPOCH, timedelta(0))]
        self.segments.append((now, offset))
        if len(self.segments) > self.MAX_SEGMENTS:
            self.segments = self.segments[-self.MAX_SEGMENTS:]

    def set_now(self, sim: datetime) -> None:
        self.set_offset(sim - self._real_now())

    def real_now(self) -> datetime:
        return self._real_now()

    def now(self) -> datetime:
        return self._real_now() + self.offset

    def to_sim(self, real: datetime) -> datetime:
        """The simulated time at which something happened at ``real``."""
        offset = self.segments[0][1]
        for start, seg_offset in self.segments:
            if start > real:
                break
            offset = seg_offset
        return real + offset

    def real_ranges(self, sim_start: datetime, sim_end: datetime) -> list[tuple[datetime, datetime]]:
        """The stretches of real time whose simulated time falls in [sim_start, sim_end)."""
        ranges = []
        for i, (start, offset) in enumerate(self.segments):
            stop = self.segments[i + 1][0] if i + 1 < len(self.segments) else _FAR_FUTURE
            lo, hi = max(start, sim_start - offset), min(stop, sim_end - offset)
            if lo < hi:
                ranges.append((lo, hi))
        return ranges

    def today(self) -> date:
        return ny_day(self.now())

    def to_json(self) -> str:
        return json.dumps([[s.isoformat(), o.total_seconds()] for s, o in self.segments])

    def load_json(self, text: str | None) -> None:
        if not text:
            return
        self.segments = [(datetime.fromisoformat(s), timedelta(seconds=o)) for s, o in json.loads(text)]


_EPOCH = datetime(2000, 1, 1, tzinfo=UTC)
_FAR_FUTURE = datetime(9000, 1, 1, tzinfo=UTC)


def ny_day(moment: datetime) -> date:
    return moment.astimezone(NY).date()


def day_start(day: date) -> datetime:
    """Midnight starting ``day`` in New York, as an aware UTC datetime."""
    return datetime.combine(day, time(0), tzinfo=NY).astimezone(UTC)


def draw_time(day: date) -> datetime:
    """6:00 AM on ``day`` in New York, when its games are drawn, in UTC."""
    return datetime.combine(day, DRAW_AT, tzinfo=NY).astimezone(UTC)


def day_bounds(day: date) -> tuple[datetime, datetime]:
    """[start, end) of a New York day in UTC. 23 or 25 hours on DST days."""
    return day_start(day), day_start(day + timedelta(days=1))


def parse_ny_datetime(text: str) -> datetime:
    """Parse 'YYYY-MM-DD HH:MM[:SS]' (or a bare date) as New York time."""
    text = text.strip().replace("T", " ")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            naive = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return naive.replace(tzinfo=NY).astimezone(UTC)
    raise ValueError(f"not a date and time: {text!r}")


def parse_day(text: str) -> date:
    return date.fromisoformat(text.strip())


# ---- periods (SCR-6, SCR-7) --------------------------------------------------


@dataclass(frozen=True)
class Period:
    kind: str  # day | week | month | year | all
    start: date | None  # None for all-time
    end: date  # inclusive

    @property
    def label(self) -> str:
        if self.kind == "day":
            return long_date(self.end)
        if self.kind == "week":
            return f"week of {short_date(self.start)} – {short_date(self.end)}"
        if self.kind == "month":
            return self.end.strftime("%B %Y")
        if self.kind == "year":
            return str(self.end.year)
        return "all time"


def period_for(kind: str, day: date) -> Period:
    """The period of ``kind`` that contains ``day``."""
    if kind == "day":
        return Period("day", day, day)
    if kind == "week":
        start = day - timedelta(days=day.weekday())  # Monday
        return Period("week", start, start + timedelta(days=6))
    if kind == "month":
        last = calendar.monthrange(day.year, day.month)[1]
        return Period("month", day.replace(day=1), day.replace(day=last))
    if kind == "year":
        return Period("year", date(day.year, 1, 1), date(day.year, 12, 31))
    if kind == "all":
        return Period("all", None, day)
    raise ValueError(f"unknown period {kind!r}")


def periods_ending(day: date) -> list[str]:
    """Which of week, month and year end when ``day`` closes, in report order."""
    ended = []
    if day.weekday() == 6:
        ended.append("week")
    if (day + timedelta(days=1)).month != day.month:
        ended.append("month")
    if day.month == 12 and day.day == 31:
        ended.append("year")
    return ended


def long_date(day: date) -> str:
    return f"{day.strftime('%A, %B')} {day.day}, {day.year}"


def short_date(day: date | None) -> str:
    return "" if day is None else f"{day.strftime('%b')} {day.day}"
