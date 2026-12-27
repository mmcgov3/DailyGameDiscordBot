"""Text for everything the bot posts. Names are plain text, never mentions (RPT-6)."""

from __future__ import annotations

from datetime import date

from .games import Game
from .scoring import GameOutcome, Standing
from .timeutil import Period, long_date

DISCORD_LIMIT = 2000
CHUNK_LIMIT = 1900


def split_message(text: str, limit: int = CHUNK_LIMIT) -> list[str]:
    """Split on line breaks into chunks under ``limit`` (RPT-5). A single line
    longer than the limit is hard-wrapped."""
    chunks: list[str] = []
    current = ""
    for line in text.split("\n"):
        while len(line) > limit:
            if current:
                chunks.append(current)
                current = ""
            chunks.append(line[:limit])
            line = line[limit:]
        candidate = line if not current else f"{current}\n{line}"
        if len(candidate) > limit:
            chunks.append(current)
            current = line
        else:
            current = candidate
    if current.strip():
        chunks.append(current)
    return chunks or [""]


def escape(name: str) -> str:
    """Escape Discord markdown in a display name."""
    for ch in ("\\", "*", "_", "~", "`", "|", ">"):
        name = name.replace(ch, "\\" + ch)
    return name


class Names:
    """Looks up a player's current display name by user ID (INT-3)."""

    def __init__(self, names: dict[int, str]):
        self.names = names

    def __call__(self, user_id: int) -> str:
        return escape(self.names.get(user_id, f"Player {user_id}"))

    def join(self, user_ids: list[int]) -> str:
        names = sorted((self(u) for u in user_ids), key=str.lower)
        if len(names) <= 1:
            return "".join(f"**{n}**" for n in names)
        return ", ".join(f"**{n}**" for n in names[:-1]) + f" and **{names[-1]}**"


def short_game_names(games: dict[str, Game]) -> dict[str, str]:
    return {k: g.name for k, g in games.items()}


def standings_lines(rows: list[Standing], names: Names, games: dict[str, Game],
                    show_breakdown: bool = True, limit: int | None = None) -> list[str]:
    if not rows:
        return ["- _no wins yet_"]
    lines = []
    rank = 0
    previous_total = None
    for i, row in enumerate(rows[:limit] if limit else rows, start=1):
        if row.total != previous_total:
            rank = i
            previous_total = row.total
        line = f"{rank}. **{names(row.user_id)}** — {row.total}"
        if show_breakdown and row.by_game:
            parts = [f"{games[g].name} {n}" for g, n in sorted(row.by_game.items(), key=_game_order(games))]
            line += f"  ({' · '.join(parts)})"
        lines.append(line)
    return lines


def _game_order(games: dict[str, Game]):
    order = {k: i for i, k in enumerate(games)}
    return lambda item: order.get(item[0], 999)


# ---- daily cycle posts --------------------------------------------------------


def draw_announcement(day: date, drawn: list[str], games: dict[str, Game]) -> str:
    lines = [f"🚨🚨 **Good morning, daily gamers! Today's randomly selected games are:** 🚨🚨", ""]
    if not drawn:
        lines.append("_No games could be drawn today._")
    for i, key in enumerate(drawn, start=1):
        g = games[key]
        link = f" : <{g.url}>" if g.url else ""
        lines.append(f"{i}. **{g.name}** {link}")
    lines += ["", "Share your results here. Your first result for each game counts. Good luck!"]
    return "\n".join(lines)


def daily_report(day: date, outcomes: dict[str, GameOutcome], names: Names, games: dict[str, Game],
                 week: tuple[Period, list[Standing]], month: tuple[Period, list[Standing]]) -> str:
    lines = [f"🗓️ **{long_date(day)} Results**", ""]
    day_wins: dict[int, int] = {}
    for key, outcome in outcomes.items():
        name = games[key].name
        if not outcome.winners:
            lines.append(f"**{name}**: _no posts_")
            continue
        played = f"{outcome.players} played"
        lines.append(f"**{name}**: 🏆 {names.join(outcome.winners)} ({outcome.best}) · {played}")
        for u in outcome.winners:
            day_wins[u] = day_wins.get(u, 0) + 1

    if day_wins:
        lines += ["", "**Wins today**"]
        for u, n in sorted(day_wins.items(), key=lambda kv: (-kv[1], names(kv[0]).lower())):
            lines.append(f"- **{names(u)}**: {n}")

    week_period, week_rows = week
    month_period, month_rows = month
    lines += ["", f"📆 **This week** ({week_period.label.removeprefix('week of ')})"]
    lines += standings_lines(week_rows, names, games)
    lines += ["", f"📅 **{month_period.label}**"]
    lines += standings_lines(month_rows, names, games)
    return "\n".join(lines)


PERIOD_TITLES = {"week": "Weekly", "month": "Monthly", "year": "Yearly"}
PERIOD_EMOJI = {"week": "🏅", "month": "🏆", "year": "👑"}


def period_report(period: Period, rows: list[Standing], champs: list[int], names: Names,
                  games: dict[str, Game]) -> str:
    title = PERIOD_TITLES[period.kind]
    emoji = PERIOD_EMOJI[period.kind]
    lines = [f"{emoji} **{title} champion — {period.label}** {emoji}", ""]
    if not champs:
        lines.append("Nobody won a game this time.")
    elif len(champs) == 1:
        lines.append(f"Congratulations {names.join(champs)}, with **{rows[0].total}** wins! 🎉")
    else:
        lines.append(f"It's a tie! {names.join(champs)} share the title with **{rows[0].total}** wins each. 🎉")
    lines += ["", "**Final standings**"]
    lines += standings_lines(rows, names, games)

    # Breakdown by game: who won each game most often.
    per_game: dict[str, list[tuple[int, int]]] = {}
    for row in rows:
        for g, n in row.by_game.items():
            per_game.setdefault(g, []).append((row.user_id, n))
    if per_game:
        lines += ["", "**By game**"]
        for g in sorted(per_game, key=lambda k: list(games).index(k) if k in games else 999):
            entries = sorted(per_game[g], key=lambda e: (-e[1], names(e[0]).lower()))
            lines.append(f"- {games[g].name}: " + ", ".join(f"{names(u)} {n}" for u, n in entries))
    return "\n".join(lines)


def no_games_report(day: date, note: str | None) -> str:
    reason = " (the bot was offline)" if note == "offline" else ""
    return f"🗓️ **{long_date(day)}** — no games were drawn{reason}, so there are no results."


def correction_notice(day: date, game: Game, old: list[int], new: list[int], names: Names) -> str:
    was = names.join(old) if old else "nobody"
    now = names.join(new) if new else "nobody"
    return f"✏️ **Correction — {game.name}, {long_date(day)}**: the winner is now {now} (was {was})."
