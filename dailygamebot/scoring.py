"""Awarding wins and totalling them (SCR-1 to SCR-8)."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .db import StoredResult
from .games import Game, Result


@dataclass
class GameOutcome:
    game: str
    winners: list[int] = field(default_factory=list)
    best: str | None = None
    players: int = 0


def score_results(games: dict[str, Game], drawn: list[str],
                  results: list[StoredResult]) -> dict[str, GameOutcome]:
    """Pick each drawn game's winners from its non-voided results. Every
    player tied for first wins; a sole player wins; nobody played → no win."""
    by_game: dict[str, list[StoredResult]] = defaultdict(list)
    for r in results:
        if not r.voided:
            by_game[r.game].append(r)
    outcomes = {}
    for key in drawn:
        game = games[key]
        rows = by_game.get(key, [])
        outcome = GameOutcome(game=key, players=len(rows))
        if rows:
            as_results = [Result(value=r.value, puzzle=r.puzzle, penalty=r.penalty) for r in rows]
            best = game.determine_winners(as_results)
            # Match by identity, falling back to equality for games whose
            # determine_winners returns new Result objects.
            picked = [i for i, res in enumerate(as_results) if any(res is b for b in best)]
            if not picked:
                picked = [i for i, res in enumerate(as_results) if res in best]
            outcome.winners = sorted(rows[i].user_id for i in picked)
            if best:
                outcome.best = game.format(best[0])
        outcomes[key] = outcome
    return outcomes


def winners_map(outcomes: dict[str, GameOutcome]) -> dict[str, list[int]]:
    return {k: o.winners for k, o in outcomes.items() if o.winners}


@dataclass
class Standing:
    user_id: int
    total: int
    by_game: dict[str, int]


def standings(counts: dict[int, dict[str, int]]) -> list[Standing]:
    """Sort players by total wins, most first."""
    rows = [Standing(u, sum(g.values()), g) for u, g in counts.items()]
    rows = [r for r in rows if r.total > 0]
    rows.sort(key=lambda s: (-s.total, s.user_id))
    return rows


def champions(rows: list[Standing]) -> list[int]:
    """Everyone tied for the most wins shares the title (SCR-8)."""
    if not rows:
        return []
    top = rows[0].total
    return [r.user_id for r in rows if r.total == top]
