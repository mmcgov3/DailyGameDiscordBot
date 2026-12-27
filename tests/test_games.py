from datetime import date, datetime

import pytest

from dailygamebot.games import load_games
from dailygamebot.games.base import OTHER_DAILY, PACIFIC, PlaceholderGame, PuzzleAnchor, Result, find_time_seconds
from dailygamebot.games.catalog import CATALOG
from dailygamebot.timeutil import NY

GAMES = load_games()
READY = [g for g in GAMES.values() if g.scoring_ready]


@pytest.mark.parametrize("game", READY, ids=lambda g: g.key)
def test_samples_pass(game):
    """GAM-5: every ready game passes its sample share texts."""
    assert game.self_test() == []


def test_placeholder_loads_and_never_parses():
    """GAM-4. No game is a placeholder now, but new ones start as one."""
    class Soon(PlaceholderGame):
        key, name, category = "soon", "Soon", OTHER_DAILY

    game = Soon()
    assert not game.scoring_ready
    assert game.parse("Soon #12 | 1:00\nWith no hints") is None
    assert game.expected_puzzle(date(2027, 1, 1)) is None


def test_catalog_has_fourteen_ready_games():
    assert len(READY) == len(CATALOG) == 14
    assert len({cls.key for cls in CATALOG}) == len(CATALOG)


def test_wordle_parsing():
    w = GAMES["wordle"]
    assert w.parse("Wordle 1,618 3/6") == Result(3, 1618)
    assert w.parse("Wordle 1.618 4/6*") == Result(4, 1618)
    assert w.parse("Wordle 1618 X/6") == Result(7, 1618)
    assert w.parse("  wordle 1,618 2/6\n\n🟩🟩🟩🟩🟩") == Result(2, 1618)
    assert w.parse("Wordle 3/6") == Result(3, None)
    assert w.format(Result(7)) == "X/6"
    assert w.parse("Wordle 1,618 7/6") is None
    assert w.parse("I love Wordle 1,618 3/6") is None


def test_wordle_failure_still_wins_alone_but_loses_to_any_solve():
    w = GAMES["wordle"]
    assert w.determine_winners([Result(7)]) == [Result(7)]
    assert w.determine_winners([Result(7), Result(6)]) == [Result(6)]


def test_whole_word_rule():
    """INT-2: "Zipped through that in 0:30" is not a Zip result."""
    z = GAMES["zip"]
    assert z.parse("Zipped through that in 0:30") is None
    assert z.parse("zip #262 | 0:30\nWith no hints").value == 30
    assert z.parse("Today was fun\nZip #262 | 0:30") is None  # name must be on the first line


def test_hint_penalty():
    """SCR-2"""
    q = GAMES["queens"]
    assert q.parse("Queens #534 | 2:05\nWith no hints").value == 125
    hinted = q.parse("Queens #534 | 2:05")
    assert hinted.value == 185 and hinted.penalty == 60
    assert q.format(hinted) == "3:05 (incl. +1:00 hints)"


def test_time_parsing():
    assert find_time_seconds("Zip #1 | 0:37") == 37
    assert find_time_seconds("Tango #1 | 12:05") == 725
    assert find_time_seconds("Tango #1 | 1:02:03") == 3723
    assert find_time_seconds("at 1:75") is None
    assert find_time_seconds("no time here") is None


def test_wordle_expected_puzzle():
    assert GAMES["wordle"].expected_puzzle(date(2025, 11, 23)) == 1618


def test_linkedin_without_anchor_uses_release_time():
    """INT-7: before 3:00 AM New York the LinkedIn post must be yesterday's puzzle."""
    z = load_games()["zip"]
    z.anchor = None
    r = z.parse("Zip #300 | 0:40\nWith no hints")
    day = date(2027, 1, 5)
    assert not z.is_current(r, day, datetime(2027, 1, 5, 1, 0, tzinfo=NY))
    assert z.is_current(r, day, datetime(2027, 1, 5, 3, 0, tzinfo=NY))
    assert z.release_moment(day) == datetime(2027, 1, 5, 0, 0, tzinfo=PACIFIC)


def test_linkedin_with_anchor_checks_number():
    z = load_games()["zip"]
    z.anchor = PuzzleAnchor(300, date(2027, 1, 5))
    assert z.expected_puzzle(date(2027, 1, 7)) == 302
    noon = datetime(2027, 1, 7, 12, 0, tzinfo=NY)
    assert z.is_current(z.parse("Zip #302 | 0:40"), date(2027, 1, 7), noon)
    assert not z.is_current(z.parse("Zip #301 | 0:40"), date(2027, 1, 7), noon)


@pytest.mark.parametrize(
    "key, number",
    [("zip", 649), ("tango", 810), ("queens", 970), ("crossclimb", 970), ("patches", 284), ("wend", 201), ("sumbreak", 39)],
)
def test_linkedin_anchors_match_published_numbers(key, number):
    """Puzzle numbers that answer sites listed for Dec 26, 2026."""
    assert GAMES[key].expected_puzzle(date(2026, 12, 26)) == number


# ---- the other daily games ---------------------------------------------------


@pytest.mark.parametrize("key", ["freehandfun", "krillion", "jetish", "noillirk"])
def test_highest_score_wins(key):
    g = GAMES[key]
    assert g.determine_winners([Result(95), Result(110), Result(110)]) == [Result(110), Result(110)]
    assert g.determine_winners([]) == []


@pytest.mark.parametrize("key, day, number", [
    ("freehandfun", date(2027, 1, 1), 366), ("krillion", date(2026, 11, 30), 138),
    ("jetish", date(2026, 10, 18), 1), ("noillirk", date(2026, 9, 27), 1),
    ("poople", date(2025, 8, 15), 1), ("kabloom", date(2026, 10, 26), 1),
])
def test_other_daily_puzzle_numbers(key, day, number):
    """Dates come from the sites' own numbering, not from the samples."""
    assert GAMES[key].expected_puzzle(day) == number


def test_freehand_classic_only():
    g = GAMES["freehandfun"]
    assert g.parse("https://freehand.fun No.358 · Chaos\n120/150") is None
    assert g.parse("freehand.fun No.358 · Classic\n7/150") == Result(7, 358)
    assert g.parse("https://freehand.fun No.358 · Classic\n28/30") is None
    assert g.parse_correction("151") is None


def test_krillion_one_line_and_other_modes():
    g = GAMES["krillion"]
    assert g.parse("Krillion #162 🦐 1,380  🦑🐟") == Result(1380, 162)
    assert g.parse("Krillion ⟲ #150 🦐 380  🦑") is None
    assert g.parse("Krillion ∞ #3 🦐 380  🦑") is None
    assert g.parse("Krillion Shuffle ∞ 🦐 380  🦑") is None


def test_jetish_and_noillirk_formats():
    j, n = GAMES["jetish"], GAMES["noillirk"]
    assert j.parse("Plain #68 ✈ 980 m") == Result(980, 68)  # no emoji variation selector
    assert j.parse("Plain talk: I flew 900 m") is None
    assert n.parse("Noillirk 🎈 The Daily Climb · No. 89 · 90m") == Result(90, 89)
    assert n.parse("Noillirk 🎈 Endless · 1,610m") is None


def test_poople_hints_add_steps():
    g = GAMES["poople"]
    assert g.parse("Poople #497 10/6 (1 hint)\n⬜") == Result(11, 497, 1)
    assert g.parse("Poople #498 4/4\n🟫") == Result(4, 498)  # the second number changes daily
    assert g.determine_winners([Result(9), Result(10)]) == [Result(9)]


def test_kabloom_tiebreaker():
    g = GAMES["kabloom"]

    def result(score, line=""):
        return g.parse(f"Kabloom #60 · 7/8 time 🌋 {score}/8\n🧗🌋☁️\n{line}")

    fast, slow = result(8, "⏱️ Top in 1:08 · faster than 45%"), result(8, "⏱️ Top in 1:20")
    five, five_slow = result(5, "⏱️ Q5 in 0:40"), result(5, "⏱️ Q5 in 2:00")
    five_none = result(5)
    assert g.determine_winners([slow, fast, five]) == [fast]
    assert g.determine_winners([fast, fast]) == [fast, fast]  # still tied: both win
    assert g.determine_winners([five_none, five_slow, five]) == [five]
    assert g.determine_winners([five_none, five_slow]) == [five_slow]
    assert [g.format(r) for r in (slow, five, five_none)] == ["8/8 in 1:20", "5/8 in 0:40", "5/8"]
    assert g.format(result(0)) == "0/8"


@pytest.mark.parametrize("key, text, shown", [
    ("freehandfun", "106", "106/150"), ("krillion", "380", "380"), ("jetish", "5,694 m", "5,694 m"),
    ("noillirk", "1610", "1,610m"), ("poople", "9", "9 steps"),
    ("poople", "9/6 (2 hints)", "11 steps (incl. +2 hints)"),
    ("kabloom", "8/8 1:08", "8/8 in 1:08"), ("kabloom", "5/8", "5/8"),
])
def test_admin_corrections(key, text, shown):
    g = GAMES[key]
    assert g.format(g.parse_correction(text)) == shown
    assert g.parse_correction(g.correction_example) is not None
    assert g.parse_correction("oops") is None
