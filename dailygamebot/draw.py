"""The weighted daily draw (SEL-1 to SEL-3)."""

from __future__ import annotations

import random
from collections.abc import Collection

from .games import Game

DAILY_GAME_COUNT = 5


def eligible_games(games: dict[str, Game], settings: dict[str, tuple[bool, int]],
                   verified: Collection[str]) -> dict[str, int]:
    """{key: weight} for games that are on, ready, passing their samples, and weighted above 0."""
    out = {}
    for key, game in games.items():
        enabled, weight = settings.get(key, (False, 0))
        if enabled and game.scoring_ready and key in verified and weight > 0:
            out[key] = weight
    return out


def weighted_draw(weights: dict[str, int], count: int = DAILY_GAME_COUNT,
                  rng: random.Random | None = None) -> list[str]:
    """Draw ``count`` different games one at a time, each remaining game's
    chance proportional to its weight. Fewer games than ``count`` → all of them."""
    rng = rng or random.SystemRandom()
    pool = {k: w for k, w in weights.items() if w > 0}
    picked: list[str] = []
    while pool and len(picked) < count:
        keys = list(pool)
        choice = rng.choices(keys, weights=[pool[k] for k in keys], k=1)[0]
        picked.append(choice)
        del pool[choice]
    return picked
