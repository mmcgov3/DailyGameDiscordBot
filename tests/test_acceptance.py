"""The release 1 acceptance tests, run against a fake Discord."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

from dailygamebot.backup import backup_database
from dailygamebot.commands.common import UsageError, require_admin, scored_channel
from dailygamebot.db import Database
from dailygamebot.draw import weighted_draw
from dailygamebot.games.base import PuzzleAnchor
from dailygamebot.timeutil import period_for

from .conftest import BRI, GAMES_POST, GENERAL, MATT, PRIVATE, SAM, Harness, linkedin_text, wordle_text

FIVE = ["wordle", "zip", "tango", "queens", "crossclimb"]
MON = date(2027, 1, 4)


def ready(harness, day=MON, games=FIVE, start=None):
    h = harness(start=start or f"{day.isoformat()}T09:00:00", first_day=day)
    h.force_draw(day, games)
    h.tick()
    return h


def wins(h, channel=PRIVATE, day=MON):
    return h.db.wins_for_day(channel, day)


# ---- SEL ---------------------------------------------------------------------


def test_restart_after_draw_keeps_draw_and_does_not_reannounce(harness):
    """SEL-5"""
    h = harness(start="2027-01-04T06:00:00")
    h.tick()
    drawn = h.db.get_draw(MON)
    assert len(drawn) == 5
    announcements = [t for _, t in h.gateway.sent if GAMES_POST in t]
    assert len(announcements) == 2  # private and general

    restarted = Harness(h.now_ny(), first_day=MON, db=h.db, gateway=h.gateway)
    restarted.tick()
    assert restarted.db.get_draw(MON) == drawn
    assert len([t for _, t in h.gateway.sent if GAMES_POST in t]) == 2


def test_same_five_in_both_channels(harness):
    """SEL-1"""
    h = harness(start="2027-01-04T06:00:00")
    h.tick()
    private, general = h.gateway.sent_to(PRIVATE), h.gateway.sent_to(GENERAL)
    assert private == general and len(private) == 1


def test_weight_zero_absent_from_100_draws(harness):
    """SEL-2, SEL-4"""
    h = harness()
    h.db.set_weight("zip", 0)
    weights = h.engine.eligible()
    assert "zip" not in weights
    seen = Counter()
    for _ in range(100):
        seen.update(weighted_draw(weights))
    assert seen["zip"] == 0
    assert set(weights) == set(h.games) - {"zip"}


def test_fewer_than_five_eligible_uses_all_and_alerts(harness):
    """SEL-6"""
    h = harness(start="2027-01-04T06:00:00")
    keep = {"crossclimb", "patches", "wend", "wordle"}
    for key in set(h.games) - keep:
        h.db.set_enabled(key, False)
    h.tick()
    assert sorted(h.db.get_draw(MON)) == ["crossclimb", "patches", "wend", "wordle"]
    assert any("Only 4 game(s)" in a for a in h.gateway.alerts)


def test_announcement_lists_games_and_links(harness):
    """SEL-7"""
    h = ready(harness)
    text = h.gateway.sent_to(PRIVATE)[0]
    assert "**Wordle**  : <https://www.nytimes.com/games/wordle/index.html>" in text
    assert "**Zip**  : <https://www.linkedin.com/games/zip/>" in text


# ---- INT ---------------------------------------------------------------------


def test_first_result_counts(harness):
    """INT-5: post 4/6 then 3/6 → 4/6 is kept."""
    h = ready(harness)
    assert h.post(MATT, wordle_text(MON, "4"))[0] == "inserted"
    assert h.post(MATT, wordle_text(MON, "3"))[0] == "ignored"
    [r] = h.db.results_for_day(PRIVATE, MON)
    assert r.display == "4/6"


def test_yesterdays_linkedin_puzzle_after_midnight_does_not_block(harness):
    """INT-7, no anchor: yesterday's Zip at 1:00 AM, then today's at 9:00 AM."""
    tue = MON + timedelta(days=1)
    h = harness(start="2027-01-05T00:00:40", first_day=MON)
    h.games["zip"].anchor = None
    h.force_draw(MON, FIVE)
    h.force_draw(tue, FIVE)
    h.tick()
    h.at("2027-01-05T01:00:00")
    assert h.post(MATT, linkedin_text("Zip", "0:30", 300))[0] == "ignored"
    h.at("2027-01-05T09:00:00")
    assert h.post(MATT, linkedin_text("Zip", "0:55", 301))[0] == "inserted"
    [r] = h.db.results_for_day(PRIVATE, tue)
    assert r.display == "0:55"


def test_puzzle_number_checked_when_anchor_known(harness):
    """INT-7, anchor known: an old puzzle posted at 9:00 AM is ignored too."""
    tue = MON + timedelta(days=1)
    h = harness(start="2027-01-05T09:00:00", first_day=tue)
    h.games["zip"].anchor = PuzzleAnchor(300, MON)
    h.force_draw(tue, FIVE)
    h.tick()
    assert h.post(MATT, linkedin_text("Zip", "0:30", 300))[0] == "ignored"
    assert h.post(MATT, linkedin_text("Zip", "0:50", 301))[0] == "inserted"


def test_wordle_wrong_number_ignored(harness):
    h = ready(harness)
    assert h.post(MATT, wordle_text(MON - timedelta(days=1), "2"))[0] == "ignored"
    assert h.post(MATT, wordle_text(MON, "5"))[0] == "inserted"


def test_game_outside_the_five(harness):
    """INT-6: no reaction, nothing stored."""
    h = ready(harness)
    outcome, msg = h.post(MATT, linkedin_text("Wend", "1:00"))
    assert outcome == "ignored"
    assert h.db.results_for_day(PRIVATE, MON) == []
    assert (PRIVATE, msg.id) not in h.gateway.reactions


def test_check_mark_on_recorded_results(harness):
    """INT-8"""
    h = ready(harness)
    _, msg = h.post(MATT, wordle_text(MON, "4"))
    assert (PRIVATE, msg.id) in h.gateway.reactions


def test_day_boundary(harness):
    """Daily cycle step 1: 11:59:59 PM and 12:00:00 AM land on different days."""
    tue = MON + timedelta(days=1)
    h = ready(harness)
    h.force_draw(tue, FIVE)
    h.at("2027-01-04T23:59:59", tick=False)
    assert h.post(MATT, wordle_text(MON, "4"))[0] == "inserted"
    h.at("2027-01-05T00:00:00", tick=False)
    assert h.post(BRI, wordle_text(tue, "3"))[0] == "inserted"
    assert [r.user_id for r in h.db.results_for_day(PRIVATE, MON)] == [MATT]
    assert [r.user_id for r in h.db.results_for_day(PRIVATE, tue)] == [BRI]


def test_display_name_change_keeps_one_row(harness):
    """INT-3"""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "3"), name="Matt")
    h.at("2027-01-05T00:01:00")
    h.post(MATT, linkedin_text("Zip", "0:30"), name="Matthew the Great")
    assert h.db.player_count() == 1
    assert h.db.player_names()[MATT] == "Matthew the Great"
    rows = h.engine.period_standings(PRIVATE, period_for("week", MON))
    assert rows[0].user_id == MATT and rows[0].total == 1


def test_channels_are_separate(harness):
    """INT-4, CMD-2"""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "3"), channel=PRIVATE)
    h.post(SAM, wordle_text(MON, "4"), channel=GENERAL)
    h.at("2027-01-05T00:01:00")
    assert wins(h, PRIVATE) == {"wordle": [MATT]}
    assert wins(h, GENERAL) == {"wordle": [SAM]}


def test_edited_or_deleted_message_keeps_result(harness):
    """INT-9: the result stays even when the message is gone from history."""
    h = ready(harness)
    _, msg = h.post(MATT, wordle_text(MON, "3"))
    h.gateway.messages[PRIVATE].remove(msg)
    h.at("2027-01-05T00:01:00")
    assert wins(h) == {"wordle": [MATT]}


def test_missed_earlier_post_replaces_later_one(harness):
    """INT-5 with INT-10: an earlier post found on reread wins over a later one."""
    h = ready(harness)
    h.offline = True
    _, early = h.post(MATT, wordle_text(MON, "5"))
    h.offline = False
    h.at("2027-01-04T10:00:00")
    outcome, msg_late = h.post(MATT, wordle_text(MON, "2"))  # recorded live first
    assert outcome == "inserted"
    h.engine.today_reread = None  # as after a reconnect
    h.tick()
    [r] = h.db.results_for_day(PRIVATE, MON)
    assert r.message_id == early.id and r.display == "5/6"
    assert (PRIVATE, msg_late.id) not in h.gateway.reactions


# ---- SCR ---------------------------------------------------------------------


def test_tie_gives_both_a_win(harness):
    """SCR-3"""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "3"))
    h.post(BRI, wordle_text(MON, "3"))
    h.post(SAM, wordle_text(MON, "5"))
    h.at("2027-01-05T00:01:00")
    assert wins(h) == {"wordle": [MATT, BRI]}


def test_sole_failed_wordle_wins(harness):
    """SCR-1, SCR-4"""
    h = ready(harness)
    h.post(BRI, wordle_text(MON, "X"))
    h.at("2027-01-05T00:01:00")
    assert wins(h) == {"wordle": [BRI]}


def test_lowest_time_with_hint_penalty(harness):
    """SCR-2"""
    h = ready(harness)
    h.post(MATT, linkedin_text("Queens", "1:00", hints=True))   # 2:00 after penalty
    h.post(BRI, linkedin_text("Queens", "1:30"))                 # 1:30
    h.at("2027-01-05T00:01:00")
    assert wins(h) == {"queens": [BRI]}


def test_sumbreak_real_share_texts(harness):
    """SCR-2 with real texts: 0:17 without "no hints" (1:17) loses to 0:33 and 0:34."""
    h = ready(harness, games=["wordle", "zip", "tango", "queens", "sumbreak"])
    h.games["sumbreak"].anchor = None  # the real texts are from three different days
    texts = [s.text for s in h.games["sumbreak"].samples]
    for user, text in zip((MATT, BRI, SAM), texts):
        outcome, msg = h.post(user, text)
        assert outcome == "inserted"
        assert (PRIVATE, msg.id) in h.gateway.reactions
    h.at("2027-01-05T00:01:00")
    assert wins(h) == {"sumbreak": [MATT]}
    assert any("**Sumbreak**: 🏆 **Matt** (0:33) · 3 played" in t for t in h.gateway.sent_to(PRIVATE))


DEC24 = date(2026, 12, 24)
OTHERS = ["freehandfun", "krillion", "jetish", "poople", "kabloom"]


def test_other_daily_games_end_to_end(harness):
    """Real share texts from Dec 24, 2026, each against a worse result."""
    h = ready(harness, day=DEC24, games=OTHERS)
    worse = {
        "freehandfun": ("106/150", "99/150"),
        "krillion": ("380", "95"),
        "jetish": ("5,694 m", "980 m"),      # would win if compared as text
        "poople": ("9/6", "8/6 (2 hints)"),  # 10 with hints
        "kabloom": ("Top in 1:08", "Top in 1:09"),
    }
    for key, (old, new) in worse.items():
        text = h.games[key].samples[0].text
        assert old in text
        assert h.post(BRI, text.replace(old, new, 1))[0] == "inserted", key
        assert h.post(MATT, text)[0] == "inserted", key
    h.at("2026-12-25T00:01:00")
    assert wins(h, day=DEC24) == {key: [MATT] for key in OTHERS}
    report = h.gateway.sent_to(PRIVATE)[-1]
    for shown in ("(106/150)", "(380)", "(5,694 m)", "(9 steps)", "(8/8 in 1:08)"):
        assert shown in report


def test_noillirk_after_seven_pm_is_tomorrows_puzzle(harness):
    """INT-7: Noillirk resets at midnight UTC, 7 PM in New York."""
    h = ready(harness, day=DEC24, games=["noillirk"])
    today = h.games["noillirk"].samples[0].text
    tomorrow = today.replace("No. 89", "No. 90")
    h.at("2026-12-24T20:00:00")
    assert h.post(MATT, tomorrow)[0] == "ignored"
    assert h.post(MATT, today)[0] == "inserted"  # the first result wasn't used up
    h.force_draw(date(2026, 12, 25), ["noillirk"])
    h.at("2026-12-25T09:00:00")
    assert h.post(MATT, tomorrow)[0] == "inserted"


def test_rescore_twice_keeps_totals(harness):
    """SCR-5"""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "3"))
    h.post(BRI, linkedin_text("Zip", "0:40"))
    h.at("2027-01-05T00:01:00")
    before = h.db.win_counts(PRIVATE, None, date(2027, 12, 31))
    for _ in range(2):
        plan = h.run(h.engine.preview_rescore(PRIVATE, MON))
        assert not plan.changes_winners
        h.run(h.engine.apply_rescore(MATT, plan))
    assert h.db.win_counts(PRIVATE, None, date(2027, 12, 31)) == before


def test_late_result_for_closed_day_needs_rescore(harness):
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "4"))
    h.at("2027-01-05T00:01:00")
    # A post that was missed: stamped Monday, discovered after Monday closed.
    h.set_time(datetime.fromisoformat("2027-01-04T20:00:00"))
    h.offline = True
    h.post(BRI, wordle_text(MON, "2"))
    h.offline = False
    h.at("2027-01-05T08:00:00")
    assert wins(h) == {"wordle": [MATT]}
    plan = h.run(h.engine.preview_rescore(PRIVATE, MON))
    assert plan.changes_winners and plan.new_wins == {"wordle": [BRI]}
    assert wins(h) == {"wordle": [MATT]}  # preview saves nothing
    h.run(h.engine.apply_rescore(MATT, plan))
    assert wins(h) == {"wordle": [BRI]}
    assert any("Correction" in t for t in h.gateway.sent_to(PRIVATE))


def test_champions_share_ties():
    from dailygamebot.scoring import Standing, champions
    rows = [Standing(1, 5, {}), Standing(2, 5, {}), Standing(3, 2, {})]
    assert champions(rows) == [1, 2]
    assert champions([]) == []


# ---- daily cycle, reports and reliability ------------------------------------


def test_results_after_midnight_then_games_at_six(harness):
    """Steps 3-5: results just after midnight, the new games at 6:00 AM."""
    tue = MON + timedelta(days=1)
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "3"))
    h.gateway.sent.clear()
    h.at("2027-01-05T00:00:10")
    assert h.gateway.sent == []  # waits 30 seconds after midnight
    h.at("2027-01-05T00:00:31")
    h.at("2027-01-05T05:59:59")
    assert h.db.get_draw(tue) is None
    private = h.gateway.sent_to(PRIVATE)
    assert len(private) == 1
    assert "Monday, January 4, 2027 Results" in private[0]
    assert "**Wordle**: 🏆 **Matt** (3/6) · 1 played" in private[0]
    assert "This week" in private[0] and "January 2027" in private[0]
    h.at("2027-01-05T06:00:00")
    assert len(h.db.get_draw(tue)) == 5
    private = h.gateway.sent_to(PRIVATE)
    assert len(private) == 2
    assert GAMES_POST in private[1]


@pytest.mark.parametrize("day, utc_hour", [(date(2027, 3, 14), 10), (date(2027, 11, 7), 11)])
def test_draw_at_six_on_clock_change_days(harness, day, utc_hour):
    """REL-4: 6:00 AM by the clock, whether the day has 23 or 25 hours."""
    from dailygamebot.timeutil import draw_time

    assert draw_time(day).hour == utc_hour
    h = harness(start=f"{day}T05:59:59", first_day=day)
    h.tick()
    assert h.db.get_draw(day) is None
    h.at(f"{day}T06:00:00")
    assert len(h.db.get_draw(day)) == 5


def test_next_draw_time(harness):
    from dailygamebot.timeutil import draw_time

    tue = MON + timedelta(days=1)
    h = harness(start="2027-01-02T12:00:00")
    assert h.engine.next_draw_at() == draw_time(MON)  # not before the first day
    h.at("2027-01-04T06:00:00")
    assert h.engine.next_draw_at() == draw_time(tue)
    h.at("2027-01-05T01:00:00")
    assert h.engine.next_draw_at() == draw_time(tue)


def test_outage_ending_before_six(harness):
    """REL-2: back at 3 AM → results go out at once, the games still wait for 6 AM."""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "4"))
    h.gateway.sent.clear()
    h.at("2027-01-05T03:00:00")
    [report] = h.gateway.sent_to(PRIVATE)
    assert "Monday, January 4, 2027 Results" in report
    h.at("2027-01-05T06:00:00")
    assert len(h.gateway.sent_to(PRIVATE)) == 2


def test_backup_includes_todays_draw(harness, tmp_path):
    """SEL-5 with REL-5: restoring today's backup must not cause a second draw."""
    tue = MON + timedelta(days=1)
    db_path = tmp_path / "live.sqlite3"
    h = ready(lambda **kw: harness(db=Database(db_path), **kw))
    copies = []

    def backup(day):
        copies.append(backup_database(db_path, tmp_path / "backups", day))
        return copies[-1]

    h.engine.backup = backup
    h.at("2027-01-05T00:01:00")
    assert copies == []
    h.at("2027-01-05T06:00:00")
    [copy] = copies
    drawn = Database(copy).get_draw(tue)
    assert len(drawn) == 5 and drawn == h.db.get_draw(tue)


def test_post_between_midnight_and_six_counts(harness):
    """Step 6"""
    tue = MON + timedelta(days=1)
    h = ready(harness)
    for key in set(h.games) - set(FIVE):
        h.db.set_enabled(key, False)  # so Tuesday's random draw is exactly FIVE
    h.at("2027-01-05T00:30:00")
    outcome, early = h.post(MATT, wordle_text(tue, "3"))
    assert outcome == "ignored"  # not drawn yet
    _, old = h.post(BRI, wordle_text(MON, "2"))  # yesterday's puzzle
    h.at("2027-01-05T01:00:00")
    h.post(BRI, linkedin_text("Zip", "0:30"))  # before the 3 AM release
    h.at("2027-01-05T04:00:00")
    h.post(BRI, linkedin_text("Zip", "0:45"))
    h.at("2027-01-05T06:00:00")
    found = {(r.game, r.user_id): r.display for r in h.db.results_for_day(PRIVATE, tue)}
    assert found == {("wordle", MATT): "3/6", ("zip", BRI): "0:45"}
    assert (PRIVATE, early.id) in h.gateway.reactions
    assert (PRIVATE, old.id) not in h.gateway.reactions


def test_sunday_december_31_report_order(harness):
    """RPT-4: day, week, month and year after midnight, then the new games at 6 AM."""
    sunday = date(2028, 12, 31)
    assert sunday.weekday() == 6
    h = harness(start="2028-12-31T09:00:00", first_day=sunday)
    h.force_draw(sunday, FIVE)
    h.force_draw(date(2029, 1, 1), FIVE)
    h.tick()
    h.post(MATT, wordle_text(sunday, "3"))
    h.gateway.sent.clear()
    h.at("2029-01-01T00:01:00")
    titles = [t.split("\n")[0] for t in h.gateway.sent_to(PRIVATE)]
    assert titles == [
        "🗓️ **Sunday, December 31, 2028 Results**",
        "🏅 **Weekly champion — week of Dec 25 – Dec 31** 🏅",
        "🏆 **Monthly champion — December 2028** 🏆",
        "👑 **Yearly champion — 2028** 👑",
    ]
    assert "Congratulations **Matt**" in h.gateway.sent_to(PRIVATE)[3]
    h.at("2029-01-01T06:00:00")
    [games] = h.gateway.sent_to(PRIVATE)[4:]
    assert GAMES_POST in games


def test_outage_over_midnight(harness):
    """REL-2: off 11 PM to 8 AM → the missed day is scored, then today's games are posted late."""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "4"))
    h.at("2027-01-04T23:00:00")
    h.offline = True
    h.at("2027-01-04T23:30:00", tick=False)
    h.post(BRI, wordle_text(MON, "2"))  # posted while the bot was down
    h.gateway.sent.clear()
    h.offline = False
    h.at("2027-01-05T08:00:00")
    assert wins(h) == {"wordle": [BRI]}
    private = h.gateway.sent_to(PRIVATE)
    assert "Monday, January 4, 2027 Results" in private[0]
    assert GAMES_POST in private[1]
    assert h.db.get_draw(MON + timedelta(days=1)) is not None


def test_whole_day_offline_records_no_games(harness):
    """REL-3"""
    h = ready(harness)
    h.offline = True
    h.at("2027-01-06T10:00:00", tick=False)
    h.offline = False
    h.tick()
    assert h.db.get_draw(MON + timedelta(days=1)) == []
    assert h.db.get_draw_note(MON + timedelta(days=1)) == "offline"
    assert len(h.db.get_draw(MON + timedelta(days=2))) == 5
    assert any("no games were drawn (the bot was offline)" in t for t in h.gateway.sent_to(PRIVATE))


def test_scoring_failure_does_not_hold_up_draw(harness):
    """The draw goes out on time; the admin is alerted; scoring retries."""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "3"))
    h.gateway.fail_history = True
    h.gateway.sent.clear()
    h.at("2027-01-05T00:00:31")
    assert any("Scoring 2027-01-04 failed" in a for a in h.gateway.alerts)
    h.at("2027-01-05T06:00:00")
    assert GAMES_POST in h.gateway.sent_to(PRIVATE)[0]
    h.gateway.fail_history = False
    h.at("2027-01-05T06:02:00")
    assert not h.db.is_scored(PRIVATE, MON)  # still waiting for the retry delay
    h.at("2027-01-05T06:06:00")
    assert wins(h) == {"wordle": [MATT]}
    assert any("Monday, January 4, 2027 Results" in t for t in h.gateway.sent_to(PRIVATE))


def test_correction_changes_winner_and_logs(harness):
    """ADM-2, ADM-3"""
    h = ready(harness)
    h.post(MATT, wordle_text(MON, "3"))
    h.post(BRI, wordle_text(MON, "4"))
    h.at("2027-01-05T00:01:00")
    wordle = h.games["wordle"]
    h.run(h.engine.correct(MATT, PRIVATE, MON, wordle, MATT, None, void=True))
    assert wins(h) == {"wordle": [BRI]}
    assert any("Correction — Wordle" in t for t in h.gateway.sent_to(PRIVATE))
    h.run(h.engine.correct(MATT, PRIVATE, MON, wordle, BRI, "2/6", void=False))
    log = h.db.conn.execute("SELECT action, old_value, new_value FROM change_log ORDER BY id").fetchall()
    assert [tuple(r) for r in log] == [("correct", "3/6", "void"), ("correct", "4/6", "2/6")]
    with pytest.raises(Exception):
        h.db.conn.execute("DELETE FROM change_log")


def test_backup_restore_matches(harness, tmp_path):
    """REL-5"""
    db_path = tmp_path / "live.sqlite3"
    h = Harness(datetime.fromisoformat("2027-01-04T09:00:00"), first_day=MON, db=Database(db_path))
    h.force_draw(MON, FIVE)
    h.tick()
    h.post(MATT, wordle_text(MON, "3"))
    h.post(BRI, linkedin_text("Zip", "0:30"))
    h.at("2027-01-05T00:01:00")
    copy = backup_database(db_path, tmp_path / "backups", MON + timedelta(days=1))
    restored = Database(copy)
    end = date(2027, 12, 31)
    for ch in (PRIVATE, GENERAL):
        assert restored.win_counts(ch, None, end) == h.db.win_counts(ch, None, end)
    assert restored.player_names() == h.db.player_names()


def test_backup_keeps_30_days(tmp_path):
    db = Database(tmp_path / "x.sqlite3")
    for i in range(40):
        backup_database(db.conn, tmp_path / "b", date(2027, 1, 1) + timedelta(days=i), keep_days=30)
    assert len(list((tmp_path / "b").glob("*.sqlite3"))) == 31


def test_nightly_backup_runs_once_per_day(harness, tmp_path):
    h = harness()
    calls = []
    h.engine.backup = lambda day: calls.append(day) or tmp_path / "b.sqlite3"
    h.force_draw(MON, FIVE)
    h.tick()
    h.tick()
    assert calls == [MON]


# ---- pinning the games post (RPT-7) --------------------------------------------

MON_GAMES, TUE_GAMES = 1, 2  # the first and second games posts sent


def test_games_pinned_until_results(harness):
    h = ready(harness)
    for ch in (PRIVATE, GENERAL):
        assert h.gateway.pinned_in(ch) == [MON_GAMES]
    h.at("2027-01-05T00:00:10")
    assert h.gateway.pinned_in(PRIVATE) == [MON_GAMES]  # results aren't out yet
    h.at("2027-01-05T00:00:31")
    assert h.gateway.pinned == []
    h.at("2027-01-05T06:00:00")
    h.tick()
    for ch in (PRIVATE, GENERAL):
        assert h.gateway.pinned_in(ch) == [TUE_GAMES]


def test_pin_survives_restart(harness):
    h = ready(harness)
    restarted = Harness(h.now_ny(), first_day=MON, db=h.db, gateway=h.gateway)
    restarted.tick()
    assert restarted.gateway.pinned_in(PRIVATE) == [MON_GAMES]  # not pinned twice
    restarted.at("2027-01-05T00:01:00")
    assert restarted.gateway.pinned == []


def test_late_results_keep_yesterdays_pin(harness):
    """Matthew's choice: yesterday's games stay pinned until their results go out."""
    h = ready(harness)
    h.gateway.fail_history = True
    h.at("2027-01-05T00:00:31")
    h.at("2027-01-05T06:00:00")
    assert h.gateway.pinned_in(PRIVATE) == [MON_GAMES, TUE_GAMES]
    h.gateway.fail_history = False
    h.at("2027-01-05T06:06:00")
    assert h.gateway.pinned_in(PRIVATE) == [TUE_GAMES]


def test_pin_failure_alerts_once_and_blocks_nothing(harness):
    h = harness()
    h.force_draw(MON, FIVE)
    h.gateway.fail_pins = True
    h.tick()
    h.engine._pin_retry = dict.fromkeys(h.engine._pin_retry, 0)  # five minutes pass
    h.tick()
    assert len(h.gateway.sent_to(PRIVATE)) == 1
    assert h.post(MATT, wordle_text(MON, "3"))[0] == "inserted"
    alerts = [a for a in h.gateway.alerts if "Pin Messages" in a]
    assert len(alerts) == 2 and {str(PRIVATE), str(GENERAL)} == {a.split("<#")[1].split(">")[0] for a in alerts}
    h.gateway.fail_pins = False
    h.tick()
    assert h.gateway.pinned == []  # waits for the retry time
    h.engine._pin_retry = dict.fromkeys(h.engine._pin_retry, 0)
    h.tick()
    assert h.gateway.pinned_in(PRIVATE) == [MON_GAMES]


def test_failed_unpin_is_retried(harness):
    h = ready(harness)
    h.gateway.fail_pins = True
    h.at("2027-01-05T00:01:00")
    assert any("Monday, January 4, 2027 Results" in t for t in h.gateway.sent_to(PRIVATE))
    assert h.gateway.pinned_in(PRIVATE) == [MON_GAMES]
    h.gateway.fail_pins = False
    h.engine._pin_retry.clear()
    h.tick()
    assert h.gateway.pinned == [] and h.db.pins() == []


def test_deleted_games_post_is_forgotten(harness):
    h = ready(harness)
    h.gateway.deleted = {m for _, m in h.gateway.pinned}
    h.at("2027-01-05T00:01:00")
    assert h.db.pins() == [] and h.gateway.alerts == []


def test_unpin_before_wipe(harness):
    h = ready(harness)
    assert h.run(h.engine.unpin_all()) == 0
    h.db.wipe()
    assert h.gateway.pinned == [] and h.db.pins() == []


def test_only_the_bots_own_pin_notice_is_deleted():
    import discord

    from dailygamebot.discord_bot import DailyGameBot

    class Notice:
        type = discord.MessageType.pins_add
        guild = None

        def __init__(self, author_id):
            self.author = SimpleNamespace(id=author_id, bot=author_id == 77)
            self.deleted = False

        async def delete(self):
            self.deleted = True

    bot = SimpleNamespace(user=SimpleNamespace(id=77))
    mine, other = Notice(77), Notice(5)
    for notice in (mine, other):
        asyncio.run(DailyGameBot.on_message(bot, notice))
    assert mine.deleted and not other.deleted


# ---- commands ------------------------------------------------------------------


def _bot(h):
    return SimpleNamespace(engine=h.engine, cfg=SimpleNamespace(admin_user_id=MATT))


def test_private_standings_not_shown_elsewhere(harness):
    """CMD-3: commands use the channel they're run in; elsewhere they refuse."""
    h = ready(harness)
    bot = _bot(h)
    assert scored_channel(bot, SimpleNamespace(channel_id=GENERAL)).channel_id == GENERAL
    with pytest.raises(UsageError):
        scored_channel(bot, SimpleNamespace(channel_id=12345))
    h.post(MATT, wordle_text(MON, "3"), channel=PRIVATE)
    h.at("2027-01-05T00:01:00")
    assert h.engine.period_standings(GENERAL, period_for("all", MON)) == []


def test_non_admin_refused(harness):
    """ADM-1"""
    h = ready(harness)
    bot = _bot(h)
    with pytest.raises(UsageError):
        require_admin(bot, SimpleNamespace(user=SimpleNamespace(id=BRI)))
    require_admin(bot, SimpleNamespace(user=SimpleNamespace(id=MATT)))


def test_simulated_outage_with_clock_jumps(harness):
    """HST-6: the REL-2 test as run on the test copy, with /simulate jumps."""
    from dailygamebot.timeutil import parse_ny_datetime

    h = ready(harness)
    h.post(MATT, wordle_text(MON, "4"))
    h.clock.set_now(parse_ny_datetime("2027-01-04 23:00"))  # /simulate time
    h.tick()
    h.offline = True                                         # docker compose stop
    h.real_now += timedelta(minutes=30)
    h.post(BRI, wordle_text(MON, "2"))
    h.real_now += timedelta(minutes=5)
    h.offline = False                                        # start again
    h.clock.set_now(parse_ny_datetime("2027-01-05 08:00"))  # /simulate time
    h.tick()
    assert wins(h) == {"wordle": [BRI]}
    assert h.db.get_draw(MON + timedelta(days=1)) is not None
