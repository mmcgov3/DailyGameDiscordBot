import random
from collections import Counter
from datetime import date

from dailygamebot.draw import eligible_games, weighted_draw
from dailygamebot.games import load_games
from dailygamebot.reports import split_message
from dailygamebot.timeutil import day_bounds, period_for, periods_ending


def test_draw_gives_distinct_games():
    weights = {k: 1 for k in "abcdefg"}
    for seed in range(50):
        picked = weighted_draw(weights, rng=random.Random(seed))
        assert len(picked) == 5 == len(set(picked))


def test_draw_uses_all_when_fewer_than_five():
    assert sorted(weighted_draw({"a": 1, "b": 3})) == ["a", "b"]


def test_weights_shift_frequency():
    rng = random.Random(7)
    weights = {k: 1 for k in "abcdefg"}
    weights["a"] = 2
    seen = Counter()
    for _ in range(20000):
        seen.update(weighted_draw(weights, rng=rng))
    assert 0.86 < seen["a"] / 20000 < 0.92  # ~89% per the requirements
    assert 0.65 < seen["b"] / 20000 < 0.72  # ~67-71%


def test_eligibility():
    games = load_games()
    settings = {k: (True, 1) for k in games}
    settings["zip"] = (True, 0)
    settings["tango"] = (False, 5)
    verified = [k for k, g in games.items() if g.scoring_ready and k != "wend"]
    eligible = eligible_games(games, settings, verified)
    assert set(eligible) == set(games) - {"zip", "tango", "wend"}


def test_periods():
    friday = date(2027, 1, 1)
    week = period_for("week", friday)
    assert (week.start, week.end) == (date(2026, 12, 28), date(2027, 1, 3))
    assert period_for("month", date(2027, 2, 10)).end == date(2027, 2, 28)
    assert periods_ending(date(2027, 1, 3)) == ["week"]
    assert periods_ending(date(2027, 1, 31)) == ["week", "month"]
    assert periods_ending(date(2028, 12, 31)) == ["week", "month", "year"]
    assert periods_ending(date(2027, 1, 5)) == []


def test_dst_days():
    """REL-4: 23- and 25-hour days."""
    start, end = day_bounds(date(2027, 3, 14))
    assert (end - start).total_seconds() == 23 * 3600
    start, end = day_bounds(date(2027, 11, 7))
    assert (end - start).total_seconds() == 25 * 3600


def test_split_message():
    """RPT-5"""
    text = "\n".join(f"line {i} " + "x" * 50 for i in range(200))
    chunks = split_message(text)
    assert len(chunks) > 1
    assert all(len(c) <= 1900 for c in chunks)
    assert "\n".join(chunks) == text
    assert split_message("short") == ["short"]
    assert all(len(c) <= 1900 for c in split_message("y" * 5000))


def test_clock_offset_shifts_message_days():
    """HST-6: with a simulated clock, messages land on the simulated day, and
    keep it after the clock jumps again."""
    from datetime import datetime, timedelta

    from dailygamebot.timeutil import UTC, Clock, day_bounds, ny_day, parse_ny_datetime

    real = [datetime(2030, 6, 1, 12, 0, tzinfo=UTC)]
    clock = Clock(real_now=lambda: real[0])
    clock.set_now(parse_ny_datetime("2027-01-04 23:00"))
    real[0] += timedelta(minutes=30)
    posted = real[0]                      # simulated 23:30 on Jan 4
    real[0] += timedelta(minutes=5)
    clock.set_now(parse_ny_datetime("2027-01-05 08:00"))
    assert ny_day(clock.now()).isoformat() == "2027-01-05"
    assert clock.to_sim(posted) == parse_ny_datetime("2027-01-04 23:30")
    start, end = day_bounds(datetime(2027, 1, 4).date())
    ranges = clock.real_ranges(start, end)
    assert any(lo <= posted < hi for lo, hi in ranges)
    assert not any(lo <= real[0] < hi for lo, hi in ranges)

    restored = Clock(real_now=lambda: real[0])
    restored.load_json(clock.to_json())
    assert restored.to_sim(posted) == clock.to_sim(posted)
    assert restored.now() == clock.now()
