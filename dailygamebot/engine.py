"""The bot's core: reading results, the midnight close, the 6 AM draw, catch-up after an
outage, corrections and rescoring. Discord is reached only through the
``Gateway`` protocol so the whole cycle can be tested without it."""

from __future__ import annotations

import asyncio
import logging
import time as _time
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import AsyncIterator, Protocol

from . import reports
from .db import Database, StoredResult
from .draw import DAILY_GAME_COUNT, eligible_games, weighted_draw
from .games import Game, Result
from .scoring import GameOutcome, champions, score_results, standings, winners_map
from .timeutil import UTC, Clock, Period, day_bounds, day_start, draw_time, ny_day, period_for, periods_ending

log = logging.getLogger(__name__)

CHECK_MARK = "✅"
CLOSE_GRACE = timedelta(seconds=30)  # wait after midnight before rereading (cycle step 2)
RETRY_DELAY = timedelta(minutes=5)
PIN_RETRY_SECONDS = 300


@dataclass(frozen=True)
class IncomingMessage:
    id: int
    channel_id: int
    author_id: int
    author_name: str
    author_is_bot: bool
    created_at: datetime  # real UTC time Discord stamped
    content: str


@dataclass(frozen=True)
class ScoredChannel:
    channel_id: int
    name: str


class Gateway(Protocol):
    def history(self, channel_id: int, after: datetime, before: datetime) -> AsyncIterator[IncomingMessage]: ...
    async def send(self, channel_id: int, text: str) -> int:
        """Post a message and return its ID (the first one's, if it was split)."""
    async def pin(self, channel_id: int, message_id: int, pinned: bool = True) -> bool:
        """Pin or unpin a message. False if the message no longer exists."""
    async def react(self, channel_id: int, message_id: int, emoji: str, add: bool = True) -> None: ...
    async def alert(self, text: str) -> None: ...


@dataclass
class Candidate:
    channel_id: int
    day: date
    game: Game
    user_id: int
    user_name: str
    result: Result
    message_id: int
    text: str
    posted_at: datetime


@dataclass
class RescorePlan:
    channel_id: int
    day: date
    new_results: list[Candidate]
    replaced: list[tuple[StoredResult, Candidate]]
    old_wins: dict[str, list[int]]
    new_outcomes: dict[str, GameOutcome]

    @property
    def new_wins(self) -> dict[str, list[int]]:
        return winners_map(self.new_outcomes)

    @property
    def changes_winners(self) -> bool:
        return _normalise(self.old_wins) != _normalise(self.new_wins)


def _normalise(w: dict[str, list[int]]) -> dict[str, list[int]]:
    return {k: sorted(v) for k, v in w.items() if v}


@dataclass
class EngineStatus:
    started_at: float = field(default_factory=_time.time)
    last_error: str | None = None


class Engine:
    def __init__(self, db: Database, games: dict[str, Game], clock: Clock, gateway: Gateway,
                 channels: list[ScoredChannel], first_day: date | None = None,
                 backup=None):
        self.db = db
        self.games = games
        self.clock = clock
        self.gateway = gateway
        self.channels = channels
        self.channel_ids = {c.channel_id for c in channels}
        self.backup = backup  # callable(day) -> path, or None
        self.lock = asyncio.Lock()
        self.status = EngineStatus()
        self.retry_at: datetime | None = None
        self.backup_retry_at: datetime | None = None
        self.today_reread: date | None = None

        self._alerted: dict[str, float] = {}
        # (day, channel, pin or unpin) -> when to try again; kept so each problem alerts once
        self._pin_retry: dict[tuple[date, int, bool], float] = {}
        self.verified = [k for k, g in games.items() if g.scoring_ready and not g.self_test()]
        for k, g in games.items():
            if g.scoring_ready and k not in self.verified:
                log.error("game %s fails its samples and can't be drawn: %s", k, g.self_test())

        db.sync_games(games.values())
        for c in channels:
            db.upsert_channel(c.channel_id, c.name)
        stored_first = db.get_meta("first_day")
        if stored_first is None:
            stored_first = (first_day or clock.today()).isoformat()
            db.set_meta("first_day", stored_first)
        self.first_day = first_day or date.fromisoformat(stored_first)

    # =========================================================================
    # Reading results (INT-1 … INT-10)
    # =========================================================================

    def evaluate(self, msg: IncomingMessage, allow_scored_day: bool = False) -> Candidate | None:
        if msg.author_is_bot or msg.channel_id not in self.channel_ids or not msg.content:
            return None
        posted = self.clock.to_sim(msg.created_at)
        day = ny_day(posted)
        if day < self.first_day:
            return None
        found = self.identify(msg.content)
        if found is None:
            return None
        game, result = found
        drawn = self.db.get_draw(day)
        if drawn is None or game.key not in drawn:
            return None  # INT-6: not one of the day's games
        if not allow_scored_day and self.db.is_scored(msg.channel_id, day):
            return None  # the day has closed; only /admin rescore can change it
        if not game.is_current(result, day, posted):
            log.info("ignored old %s puzzle %s from %s", game.key, result.puzzle, msg.author_name)
            return None  # INT-7
        return Candidate(msg.channel_id, day, game, msg.author_id, msg.author_name, result,
                         msg.id, msg.content, posted)

    def identify(self, text: str) -> tuple[Game, Result] | None:
        for key in self.verified:
            game = self.games[key]
            result = game.parse(text)
            if result is not None:
                return game, result
        return None

    async def handle_message(self, msg: IncomingMessage) -> str:
        """Process one message. Returns what happened, for logs and tests."""
        if msg.author_is_bot or msg.channel_id not in self.channel_ids:
            return "skipped"
        self.db.upsert_player(msg.author_id, msg.author_name)
        cand = self.evaluate(msg)
        if cand is None:
            return "ignored"
        return await self.record(cand)

    async def record(self, cand: Candidate) -> str:
        outcome, old_message = self.db.insert_result(
            channel_id=cand.channel_id, day=cand.day, game=cand.game.key, user_id=cand.user_id,
            value=cand.result.value, penalty=cand.result.penalty, display=cand.game.format(cand.result),
            puzzle=cand.result.puzzle, message_id=cand.message_id, text=cand.text,
            posted_at=cand.posted_at.astimezone(UTC).isoformat(timespec="seconds"),
        )
        if outcome in ("inserted", "replaced"):
            log.info("recorded %s %s for %s on %s", cand.game.key, cand.game.format(cand.result),
                     cand.user_name, cand.day)
            await self._safe(self.gateway.react(cand.channel_id, cand.message_id, CHECK_MARK))
        if outcome == "replaced" and old_message:
            await self._safe(self.gateway.react(cand.channel_id, old_message, CHECK_MARK, add=False))
        return outcome

    async def reread(self, channel_id: int, start: datetime, end: datetime) -> int:
        """Reread a stretch of channel history (simulated times) and record any
        result that was missed (INT-10). Returns how many were recorded."""
        recorded = 0
        async for msg in self.history(channel_id, start, end):
            if msg.author_is_bot:
                continue
            self.db.upsert_player(msg.author_id, msg.author_name)
            cand = self.evaluate(msg)
            if cand is not None and (await self.record(cand)) in ("inserted", "replaced"):
                recorded += 1
        return recorded

    async def history(self, channel_id: int, start: datetime, end: datetime):
        """Messages whose (simulated) time falls in [start, end)."""
        for real_start, real_end in self.clock.real_ranges(start, end):
            async for msg in self.gateway.history(channel_id, real_start, real_end):
                yield msg

    async def reread_day(self, channel_id: int, day: date) -> int:
        start, end = day_bounds(day)
        return await self.reread(channel_id, start, end)

    # =========================================================================
    # The daily cycle
    # =========================================================================

    async def tick(self) -> None:
        """Run whatever part of the daily cycle is due. Called every few seconds,
        and on demand by /simulate. Safe to call at any time."""
        async with self.lock:
            await self._tick()

    async def _tick(self) -> None:
        now = self.clock.now()
        today = ny_day(now)
        if today < self.first_day:
            return
        past_grace = now >= day_start(today) + CLOSE_GRACE

        # Steps 1-4: close every finished day that hasn't been closed.
        day = self.next_day_to_close()
        while day < today:
            if day == today - timedelta(days=1) and not past_grace:
                break
            if self.retry_at is not None and now < self.retry_at:
                break
            try:
                await self.close_day(day)
                self.retry_at = None
            except Exception as exc:  # noqa: BLE001
                log.exception("closing %s failed", day)
                self.status.last_error = f"closing {day}: {exc!r}"
                self.retry_at = now + RETRY_DELAY
                await self._alert(f"⚠️ Scoring {day} failed: `{exc!r}`. Today's games aren't "
                                  f"affected; scoring retries every {RETRY_DELAY.seconds // 60} minutes.")
                break
            day += timedelta(days=1)

        await self.sync_pins()  # unpin the games of any day whose results are out

        if now < draw_time(today):
            return

        # Step 5, at 6 AM: draw and announce today's games, even if scoring failed.
        try:
            await self.ensure_draw(today)
        except Exception as exc:  # noqa: BLE001
            log.exception("draw for %s failed", today)
            self.status.last_error = f"draw {today}: {exc!r}"
            await self._alert(f"⚠️ Drawing or announcing the games for {today} failed: `{exc!r}`. Retrying.")
            return

        await self.sync_pins()  # pin today's games

        # Step 6: catch results posted since midnight, before the announcement.
        if self.today_reread != today:
            try:
                for ch in self.channels:
                    await self.reread(ch.channel_id, day_start(today), self.clock.now())
                self.today_reread = today
            except Exception as exc:  # noqa: BLE001
                log.exception("rereading today failed")
                await self._alert(f"⚠️ Rereading today's messages failed: `{exc!r}`. Retrying.")

        # After the draw, so restoring today's copy can't cause a second draw (SEL-5).
        await self._maybe_backup(today, now)

    def next_draw_at(self) -> datetime:
        today = self.clock.today()
        day = today if self.db.get_draw(today) is None else today + timedelta(days=1)
        return draw_time(max(day, self.first_day))

    def next_day_to_close(self) -> date:
        last = self.db.get_meta("last_closed_day")
        if last is None:
            return self.first_day
        return max(self.first_day, date.fromisoformat(last) + timedelta(days=1))

    def last_closed_day(self) -> date | None:
        last = self.db.get_meta("last_closed_day")
        return None if last is None else date.fromisoformat(last)

    async def close_day(self, day: date) -> None:
        """Score a finished day and post its reports. Every step is idempotent,
        so a retry after a failure picks up where it stopped."""
        drawn = self.db.get_draw(day)
        if drawn is None:
            drawn = self.db.create_draw(day, [], note="offline")  # REL-3
            log.warning("no draw was made for %s; recorded as a day with no games", day)

        for ch in self.channels:
            if not self.db.is_scored(ch.channel_id, day):
                if drawn:
                    await self.reread_day(ch.channel_id, day)  # step 2
                self.score_day(ch.channel_id, day)  # step 3

        for ch in self.channels:  # step 4, in order: day, week, month, year
            await self.post_reports(ch.channel_id, day)

        self.db.set_meta("last_closed_day", day.isoformat())
        log.info("closed %s", day)

    def score_day(self, channel_id: int, day: date) -> dict[str, GameOutcome]:
        outcomes = self.outcomes(channel_id, day)
        self.db.replace_wins(channel_id, day, winners_map(outcomes))
        return outcomes

    def outcomes(self, channel_id: int, day: date) -> dict[str, GameOutcome]:
        drawn = self.db.get_draw(day) or []
        return score_results(self.games, drawn, self.db.results_for_day(channel_id, day))

    async def post_reports(self, channel_id: int, day: date) -> None:
        if not self.db.was_posted(day, channel_id, "day"):
            await self.gateway.send(channel_id, self.build_daily_report(channel_id, day))
            self.db.mark_posted(day, channel_id, "day")
        for kind in periods_ending(day):
            if not self.db.was_posted(day, channel_id, kind):
                await self.gateway.send(channel_id, self.build_period_report(channel_id, kind, day))
                self.db.mark_posted(day, channel_id, kind)

    async def ensure_draw(self, day: date) -> list[str]:
        drawn = self.db.get_draw(day)
        if drawn is None:
            weights = self.eligible()
            picked = weighted_draw(weights)
            drawn = self.db.create_draw(day, picked)  # SEL-5: save before announcing
            log.info("drew %s for %s", drawn, day)
            if len(weights) < DAILY_GAME_COUNT:
                await self._alert(f"Only {len(weights)} game(s) are eligible for the draw on {day}; "
                                  f"using all of them.")  # SEL-6
        for ch in self.channels:
            if not self.db.was_posted(day, ch.channel_id, "draw"):
                message_id = await self.gateway.send(ch.channel_id,
                                                     reports.draw_announcement(day, drawn, self.games))
                with self.db.tx():
                    self.db.mark_posted(day, ch.channel_id, "draw")
                    self.db.add_pin(day, ch.channel_id, message_id)
        return drawn

    async def sync_pins(self) -> None:
        """Pin each games post until that day's results are posted (RPT-7). A
        failure here is reported and retried, and never holds up anything else."""
        for day, channel_id, message_id, pinned in self.db.pins():
            want = not self.db.was_posted(day, channel_id, "day")
            if want and pinned:
                continue
            key = (day, channel_id, want)
            if _time.monotonic() < self._pin_retry.get(key, 0):
                continue
            if not want and not pinned:  # never got pinned, so there's nothing to undo
                self.db.remove_pin(day, channel_id)
                continue
            try:
                found = await self.gateway.pin(channel_id, message_id, want)
            except Exception as exc:  # noqa: BLE001
                log.exception("%s the games post for %s failed", "pinning" if want else "unpinning", day)
                if key not in self._pin_retry:
                    await self._alert(f"⚠️ <#{channel_id}>: {'pinning' if want else 'unpinning'} the {day} "
                                      f"games post failed: `{exc!r}`. Check that the bot has the Pin "
                                      f"Messages permission there. Retrying every {PIN_RETRY_SECONDS // 60} minutes.")
                self._pin_retry[key] = _time.monotonic() + PIN_RETRY_SECONDS
                continue
            self._pin_retry.pop(key, None)
            if want and found:
                self.db.mark_pinned(day, channel_id)
            else:  # unpinned, or someone deleted the post
                self.db.remove_pin(day, channel_id)

    async def unpin_all(self) -> int:
        """Unpin every games post, before a wipe forgets them. Returns how many failed."""
        failed = 0
        for _, channel_id, message_id, pinned in self.db.pins():
            if pinned:
                try:
                    await self.gateway.pin(channel_id, message_id, False)
                except Exception:  # noqa: BLE001
                    log.exception("unpinning message %s failed", message_id)
                    failed += 1
        self._pin_retry.clear()
        return failed

    def eligible(self) -> dict[str, int]:
        return eligible_games(self.games, self.db.game_settings(), self.verified)

    async def _maybe_backup(self, today: date, now: datetime) -> None:
        if self.backup is None or self.db.get_meta("last_backup_day") == today.isoformat():
            return
        if self.backup_retry_at is not None and now < self.backup_retry_at:
            return
        try:
            path = await asyncio.to_thread(self.backup, today)
            self.db.set_meta("last_backup_day", today.isoformat())
            self.db.set_meta("last_backup_at", datetime.now(UTC).isoformat(timespec="seconds"))
            self.db.set_meta("last_backup_path", str(path))
            self.backup_retry_at = None
            log.info("backed up database to %s", path)
        except Exception as exc:  # noqa: BLE001
            log.exception("backup failed")
            self.backup_retry_at = now + timedelta(hours=1)
            await self._alert(f"⚠️ Nightly database backup failed: `{exc!r}`. Retrying in an hour.")

    # =========================================================================
    # Report text
    # =========================================================================

    def names(self) -> reports.Names:
        return reports.Names(self.db.player_names())

    def period_standings(self, channel_id: int, period: Period, games: list[str] | None = None):
        return standings(self.db.win_counts(channel_id, period.start, period.end, games))

    def build_daily_report(self, channel_id: int, day: date) -> str:
        drawn = self.db.get_draw(day) or []
        if not drawn:
            return reports.no_games_report(day, self.db.get_draw_note(day))
        week = period_for("week", day)
        month = period_for("month", day)
        return reports.daily_report(
            day, self.outcomes(channel_id, day), self.names(), self.games,
            (week, self.period_standings(channel_id, week)),
            (month, self.period_standings(channel_id, month)),
        )

    def build_period_report(self, channel_id: int, kind: str, day: date) -> str:
        period = period_for(kind, day)
        rows = self.period_standings(channel_id, period)
        return reports.period_report(period, rows, champions(rows), self.names(), self.games)

    # =========================================================================
    # Admin: corrections and rescoring
    # =========================================================================

    async def correct(self, admin_id: int, channel_id: int, day: date, game: Game, user_id: int,
                      score: str | None, void: bool) -> str:
        """Fix or void one result, then rescore the day if it was scored (ADM-2, ADM-3)."""
        existing = self.db.get_result(channel_id, day, game.key, user_id)
        target = f"{channel_id}/{day}/{game.key}/{user_id}"
        old_desc = "none" if existing is None else ("void" if existing.voided else existing.display)
        if void:
            if existing is None or existing.voided:
                raise ValueError("There's no recorded result to void.")
            self.db.void_result(existing.id)
            new_desc = "void"
        else:
            result = game.parse_correction(score or "")
            if result is None:
                raise ValueError(f"Couldn't read `{score}` as a {game.name} score. "
                                 f"Example: `{game.correction_example}`")
            display = game.format(result)
            if existing is None:
                self.db.admin_result(channel_id=channel_id, day=day, game=game.key, user_id=user_id,
                                     value=result.value, penalty=result.penalty, display=display,
                                     puzzle=result.puzzle)
            else:
                self.db.correct_result(existing.id, result.value, result.penalty, display, result.puzzle)
            new_desc = display
        self.db.log_change(admin_id, "correct", target, old_desc, new_desc)

        if self.db.is_scored(channel_id, day):
            old_wins = self.db.wins_for_day(channel_id, day)
            self.score_day(channel_id, day)
            await self._post_corrections(channel_id, day, old_wins)
        return f"{game.name} for {self.names()(user_id)} on {day}: {old_desc} → {new_desc}"

    async def preview_rescore(self, channel_id: int, day: date) -> RescorePlan:
        """Reread a past day and work out what would change, without saving."""
        existing = {(r.game, r.user_id): r for r in self.db.results_for_day(channel_id, day, include_voided=True)}
        found: dict[tuple[str, int], Candidate] = {}
        start, end = day_bounds(day)
        async for msg in self.history(channel_id, start, end):
            cand = self.evaluate(msg, allow_scored_day=True)
            if cand is None:
                continue
            key = (cand.game.key, cand.user_id)
            if key not in found or cand.message_id < found[key].message_id:
                found[key] = cand

        new_results, replaced = [], []
        merged: list[StoredResult] = [r for r in existing.values()]
        for key, cand in found.items():
            old = existing.get(key)
            stored = StoredResult(0, channel_id, day, cand.game.key, cand.user_id, cand.result.value,
                                  cand.result.penalty, cand.game.format(cand.result), cand.result.puzzle,
                                  cand.message_id, cand.text, "", False, False)
            if old is None:
                new_results.append(cand)
                merged.append(stored)
            elif (old.message_id is not None and cand.message_id < old.message_id
                  and not old.corrected and not old.voided):
                replaced.append((old, cand))
                merged = [stored if m is old else m for m in merged]

        drawn = self.db.get_draw(day) or []
        return RescorePlan(channel_id, day, new_results, replaced, self.db.wins_for_day(channel_id, day),
                           score_results(self.games, drawn, merged))

    async def apply_rescore(self, admin_id: int, plan: RescorePlan) -> None:
        for cand in plan.new_results + [c for _, c in plan.replaced]:
            await self.record(cand)
        old_wins = self.db.wins_for_day(plan.channel_id, plan.day)
        self.score_day(plan.channel_id, plan.day)
        self.db.log_change(admin_id, "rescore", f"{plan.channel_id}/{plan.day}",
                           _normalise(old_wins), _normalise(self.db.wins_for_day(plan.channel_id, plan.day)))
        await self._post_corrections(plan.channel_id, plan.day, old_wins)

    async def _post_corrections(self, channel_id: int, day: date, old_wins: dict[str, list[int]]) -> None:
        if not self.db.was_posted(day, channel_id, "day"):
            return
        new_wins = self.db.wins_for_day(channel_id, day)
        names = self.names()
        for key in self.db.get_draw(day) or []:
            before, after = sorted(old_wins.get(key, [])), sorted(new_wins.get(key, []))
            if before != after:
                await self.gateway.send(channel_id, reports.correction_notice(day, self.games[key],
                                                                              before, after, names))

    # =========================================================================
    # helpers
    # =========================================================================

    async def _alert(self, text: str) -> None:
        # Don't repeat the same alert more than once every 30 minutes.
        key = text[:60]
        now = _time.monotonic()
        if now - self._alerted.get(key, -1e9) < 1800:
            return
        self._alerted[key] = now
        try:
            await self.gateway.alert(text)
        except Exception:  # noqa: BLE001
            log.exception("couldn't post alert: %s", text)

    async def _safe(self, coro) -> None:
        try:
            await coro
        except Exception:  # noqa: BLE001
            log.warning("Discord call failed", exc_info=True)
