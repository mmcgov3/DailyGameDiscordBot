"""Test-copy-only commands to simulate a date and time (HST-6)."""

from __future__ import annotations

import asyncio
from collections import Counter
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..draw import weighted_draw
from ..timeutil import NY, day_start, parse_ny_datetime
from .common import UsageError, reply, require_admin

if TYPE_CHECKING:
    from ..discord_bot import DailyGameBot


def register(bot: "DailyGameBot", tree: app_commands.CommandTree, guild: discord.abc.Snowflake) -> None:
    engine = bot.engine
    group = app_commands.Group(name="simulate", description="Test copy only: simulate dates and times",
                               guild_ids=[guild.id])

    def save_clock() -> None:
        engine.db.set_meta("clock_segments", engine.clock.to_json())

    def set_clock(target: datetime) -> str:
        engine.clock.set_now(target)
        save_clock()
        engine.today_reread = None
        engine.retry_at = None
        asyncio.get_running_loop().create_task(engine.tick())
        return f"Bot time is now **{target.astimezone(NY):%Y-%m-%d %H:%M:%S %Z}**."

    @group.command(name="time", description="Set the bot's clock (New York time)")
    @app_commands.describe(when="YYYY-MM-DD HH:MM[:SS], New York time")
    async def sim_time(interaction: discord.Interaction, when: str):
        require_admin(bot, interaction)
        try:
            target = parse_ny_datetime(when)
        except ValueError:
            raise UsageError(f"`{when}` isn't a date and time.", "/simulate time when:2027-01-03 23:59:30") from None
        await reply(interaction, set_clock(target), shareable=False)

    @group.command(name="midnight", description="Jump to just after the next midnight and post the day's results")
    async def sim_midnight(interaction: discord.Interaction):
        require_admin(bot, interaction)
        target = day_start(engine.clock.today() + timedelta(days=1)) + timedelta(seconds=31)
        await reply(interaction, set_clock(target), shareable=False)

    @group.command(name="reset", description="Go back to real time")
    async def sim_reset(interaction: discord.Interaction):
        require_admin(bot, interaction)
        engine.clock.set_offset(timedelta(0))
        save_clock()
        engine.today_reread = None
        await reply(interaction, "Back to real time.", shareable=False)

    @group.command(name="draws", description="Run many draws without saving and show how often each game came up")
    @app_commands.describe(count="How many draws (1–10000)")
    async def sim_draws(interaction: discord.Interaction, count: app_commands.Range[int, 1, 10000] = 100):
        require_admin(bot, interaction)
        weights = engine.eligible()
        seen: Counter[str] = Counter()
        for _ in range(count):
            seen.update(weighted_draw(weights))
        lines = [f"**{count} simulated draws**", "```"]
        for key, g in engine.games.items():
            if g.scoring_ready:
                lines.append(f"{g.name:<12} weight {weights.get(key, 0):>2}  drawn {seen[key]:>5} "
                             f"({100 * seen[key] / count:5.1f}%)")
        lines.append("```")
        await reply(interaction, "\n".join(lines), shareable=False)

    @group.command(name="wipe", description="Delete all results, wins, draws and players (keeps game settings)")
    @app_commands.describe(confirm="Set True to really wipe")
    async def sim_wipe(interaction: discord.Interaction, confirm: bool = False):
        require_admin(bot, interaction)
        if not confirm:
            raise UsageError("This deletes all test data. Add `confirm:True` to go ahead.",
                             "/simulate wipe confirm:True")
        await interaction.response.defer(ephemeral=True, thinking=True)  # REL-7: unpinning can be slow
        async with engine.lock:
            stuck = await engine.unpin_all()
            engine.db.wipe()
            engine.first_day = bot.cfg.first_day or engine.clock.today()
            engine.db.set_meta("first_day", engine.first_day.isoformat())
            engine.today_reread = None
            engine.retry_at = None
        note = f" Couldn't unpin {stuck} old games post(s); unpin by hand." if stuck else ""
        await reply(interaction, f"Test data wiped. First day is now {engine.first_day}.{note}",
                    shareable=False)

    tree.add_command(group)
