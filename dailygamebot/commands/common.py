"""Helpers shared by every command: replies, the Share button, errors."""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..engine import ScoredChannel
from ..reports import split_message
from ..timeutil import PERIODS, parse_day

if TYPE_CHECKING:
    from ..discord_bot import DailyGameBot

log = logging.getLogger(__name__)

NO_MENTIONS = discord.AllowedMentions.none()

PERIOD_CHOICES = [
    app_commands.Choice(name="Day", value="day"),
    app_commands.Choice(name="Week (Mon-Sun)", value="week"),
    app_commands.Choice(name="Month", value="month"),
    app_commands.Choice(name="Year", value="year"),
    app_commands.Choice(name="All time", value="all"),
]
assert {c.value for c in PERIOD_CHOICES} == set(PERIODS)


class UsageError(app_commands.AppCommandError):
    """A command was misused. The message says what went wrong and gives a
    correct example (CMD-4)."""

    def __init__(self, problem: str, example: str | None = None):
        text = problem if example is None else f"{problem}\nExample: `{example}`"
        super().__init__(text)


class ShareView(discord.ui.View):
    """The "Share in channel" button under a private reply (CMD-1)."""

    def __init__(self, chunks: list[str]):
        super().__init__(timeout=900)
        self.chunks = chunks

    @discord.ui.button(label="Share in channel", style=discord.ButtonStyle.secondary, emoji="📣")
    async def share(self, interaction: discord.Interaction, button: discord.ui.Button):
        name = getattr(interaction.user, "display_name", interaction.user.name)
        await interaction.response.edit_message(view=None)
        for i, chunk in enumerate(self.chunks):
            if i == len(self.chunks) - 1:
                chunk = f"{chunk}\n-# Shared by {discord.utils.escape_markdown(name)}"
            await interaction.channel.send(chunk, allowed_mentions=NO_MENTIONS, suppress_embeds=True)
        self.stop()


async def reply(interaction: discord.Interaction, text: str, shareable: bool = True,
                view: discord.ui.View | None = None) -> None:
    """Send a reply only the asker can see, split if long, with a Share button."""
    chunks = split_message(text)
    for i, chunk in enumerate(chunks):
        last = i == len(chunks) - 1
        kwargs = dict(ephemeral=True, allowed_mentions=NO_MENTIONS, suppress_embeds=True)
        if last and (view is not None or shareable):
            kwargs["view"] = view if view is not None else ShareView(chunks)
        if not interaction.response.is_done():
            await interaction.response.send_message(chunk, **kwargs)
        else:
            await interaction.followup.send(chunk, **kwargs)


def scored_channel(bot: "DailyGameBot", interaction: discord.Interaction) -> ScoredChannel:
    """The scored channel the command was run in. Standings are per channel,
    so results from one are never shown in another (CMD-2, CMD-3)."""
    for ch in bot.engine.channels:
        if ch.channel_id == interaction.channel_id:
            return ch
    names = ", ".join(f"#{c.name}" for c in bot.engine.channels)
    raise UsageError(f"This command only works in a scored channel ({names}), and shows that channel's standings.")


def parse_date_option(value: str | None, default: date, option: str = "date") -> date:
    if not value:
        return default
    try:
        return parse_day(value)
    except ValueError:
        raise UsageError(f"`{value}` isn't a date. Use the YYYY-MM-DD format.",
                         f"{option}:{(default - timedelta(days=1)).isoformat()}") from None


def require_admin(bot: "DailyGameBot", interaction: discord.Interaction) -> None:
    if interaction.user.id != bot.cfg.admin_user_id:  # ADM-1
        log.warning("refused admin command from %s (%s)", interaction.user, interaction.user.id)
        raise UsageError("Only the admin can use this command. Nothing was changed.")


def find_game(bot: "DailyGameBot", value: str, ready_only: bool = False):
    value_l = value.strip().lower()
    for game in bot.engine.games.values():
        if value_l in (game.key, game.name.lower()):
            if ready_only and not game.scoring_ready:
                break
            return game
    choices = [g.name for g in bot.engine.games.values() if g.scoring_ready or not ready_only]
    raise UsageError(f"`{value}` isn't a game I know. Choose one of: {', '.join(choices)}.",
                     "game:Wordle")


def game_autocomplete(bot: "DailyGameBot", ready_only: bool):
    async def complete(interaction: discord.Interaction, current: str):
        current_l = current.lower()
        return [
            app_commands.Choice(name=g.name, value=g.key)
            for g in bot.engine.games.values()
            if (g.scoring_ready or not ready_only) and current_l in g.name.lower()
        ][:25]
    return complete
