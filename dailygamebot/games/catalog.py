"""The game catalog. Adding a game takes one module plus one entry here (GAM-3)."""

from __future__ import annotations

from .base import Game
from .crossclimb import Crossclimb
from .freehandfun import FreehandFun
from .jetish import Jetish
from .kabloom import Kabloom
from .krillion import Krillion
from .noillirk import Noillirk
from .patches import Patches
from .poople import Poople
from .queens import Queens
from .sumbreak import Sumbreak
from .tango import Tango
from .wend import Wend
from .wordle import Wordle
from .zip import Zip

CATALOG: tuple[type[Game], ...] = (
    Wordle,
    Zip,
    Tango,
    Queens,
    Crossclimb,
    Patches,
    Wend,
    Sumbreak,
    FreehandFun,
    Krillion,
    Noillirk,
    Jetish,
    Poople,
    Kabloom,
)


def load_games() -> dict[str, Game]:
    """Instantiate every game, keyed by ``key`` in catalog order."""
    return {cls.key: cls() for cls in CATALOG}
