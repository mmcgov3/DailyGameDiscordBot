"""A fake Discord and a harness that drives the engine through simulated time."""

from __future__ import annotations

import asyncio
import itertools
from datetime import date, datetime

import pytest

from dailygamebot.db import Database
from dailygamebot.engine import Engine, IncomingMessage, ScoredChannel
from dailygamebot.games import load_games
from dailygamebot.timeutil import NY, UTC, Clock

PRIVATE = 111
GENERAL = 222
ALERTS = 999
MATT, BRI, SAM = 1, 2, 3

GAMES_POST = "Today's randomly selected games"  # wording that marks a games post

_ids = itertools.count(1_000_000)


class FakeGateway:
    def __init__(self):
        self.messages: dict[int, list[IncomingMessage]] = {PRIVATE: [], GENERAL: []}
        self.sent: list[tuple[int, str]] = []
        self.alerts: list[str] = []
        self.reactions: set[tuple[int, int]] = set()
        self.fail_history = False
        self.pinned: list[tuple[int, int]] = []  # (channel, message), in pin order
        self.sent_ids: dict[int, str] = {}
        self.sent_in: dict[int, int] = {}
        self.deleted: set[int] = set()
        self.fail_pins = False

    async def history(self, channel_id, after, before):
        if self.fail_history:
            raise RuntimeError("Discord is down")
        for m in sorted(self.messages.get(channel_id, []), key=lambda m: m.id):
            if after < m.created_at < before:
                yield m

    async def send(self, channel_id, text):
        self.sent.append((channel_id, text))
        message_id = next(_ids)
        self.sent_ids[message_id] = text
        self.sent_in[message_id] = channel_id
        return message_id

    async def pin(self, channel_id, message_id, pinned=True):
        if self.fail_pins:
            raise RuntimeError("Missing Permissions")
        if message_id in self.deleted:
            return False
        if pinned:
            self.pinned.append((channel_id, message_id))
        else:
            self.pinned.remove((channel_id, message_id))
        return True

    def pinned_in(self, channel_id):
        """Which games posts are pinned in a channel: 1 is the first one sent there."""
        mine = [i for i, text in self.sent_ids.items() if self.sent_in[i] == channel_id and GAMES_POST in text]
        return [mine.index(m) + 1 for c, m in self.pinned if c == channel_id]

    async def react(self, channel_id, message_id, emoji, add=True):
        if add:
            self.reactions.add((channel_id, message_id))
        else:
            self.reactions.discard((channel_id, message_id))

    async def alert(self, text):
        self.alerts.append(text)

    def sent_to(self, channel_id):
        return [t for c, t in self.sent if c == channel_id]


class Harness:
    """Drives the engine through time. "Real" time is faked and the clock
    offset stays zero, so message timestamps and history windows agree."""

    def __init__(self, start: datetime, first_day: date | None = None, db: Database | None = None,
                 gateway: FakeGateway | None = None):
        self.real_now = datetime(2030, 1, 1, tzinfo=UTC)
        self.gateway = gateway or FakeGateway()
        self.db = db or Database(":memory:")
        self.games = load_games()
        self.clock = Clock(real_now=lambda: self.real_now)
        self.set_time(start)
        self.engine = Engine(self.db, self.games, self.clock, self.gateway,
                             [ScoredChannel(PRIVATE, "private"), ScoredChannel(GENERAL, "general")],
                             first_day=first_day)
        self.offline = False

    def set_time(self, sim: datetime) -> None:
        if sim.tzinfo is None:
            sim = sim.replace(tzinfo=NY)
        self.real_now = sim.astimezone(UTC) - self.clock.offset

    def now_ny(self) -> datetime:
        return self.clock.now().astimezone(NY)

    def run(self, coro):
        return asyncio.run(coro)

    def tick(self):
        self.run(self.engine.tick())

    def at(self, sim: datetime | str, tick: bool = True) -> "Harness":
        if isinstance(sim, str):
            sim = datetime.fromisoformat(sim)
        self.set_time(sim)
        if tick and not self.offline:
            self.tick()
        return self

    def post(self, user: int, text: str, channel: int = PRIVATE, name: str | None = None) -> tuple[str, IncomingMessage]:
        """Post at the current simulated time. While offline the message lands
        in history but the bot doesn't see it live."""
        msg = IncomingMessage(
            id=next(_ids), channel_id=channel, author_id=user,
            author_name=name or {MATT: "Matt", BRI: "Brianna", SAM: "Sam"}.get(user, f"u{user}"),
            author_is_bot=False, created_at=self.real_now, content=text,
        )
        self.gateway.messages.setdefault(channel, []).append(msg)
        if self.offline:
            return "offline", msg
        return self.run(self.engine.handle_message(msg)), msg

    def force_draw(self, day: date, games: list[str]) -> None:
        self.db.create_draw(day, games)


@pytest.fixture
def harness():
    def make(start="2027-01-04T09:00:00", first_day=date(2027, 1, 4), **kw):
        return Harness(datetime.fromisoformat(start), first_day=first_day, **kw)
    return make


def wordle_text(day: date, guesses: str) -> str:
    number = (day - date(2021, 6, 19)).days
    return f"Wordle {number:,} {guesses}/6\n\n🟩🟩🟩🟩🟩"


def linkedin_text(name: str, time_str: str, puzzle: int | None = None, hints: bool = False) -> str:
    head = f"{name} #{puzzle} | {time_str}" if puzzle is not None else f"{name} | {time_str}"
    return head + ("" if hints else "\nWith no hints")
