"""Player commands: /today, /standings, /score, /games, /help."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..games import CATEGORIES
from ..reports import Names, standings_lines
from ..timeutil import long_date, period_for
from .common import PERIOD_CHOICES, UsageError, find_game, game_autocomplete, parse_date_option, reply, scored_channel
from .help import HELP, help_overview

if TYPE_CHECKING:
    from ..discord_bot import DailyGameBot

DEFAULT_PERIOD = "month"


def register(bot: "DailyGameBot", tree: app_commands.CommandTree, guild: discord.abc.Snowflake) -> None:
    engine = bot.engine

    def default_day(period: str):
        today = engine.clock.today()
        # A day's wins exist only once it has closed, so "day" means yesterday.
        return today - timedelta(days=1) if period == "day" else today

    @tree.command(name="today", description="Today's five games and who has posted each one", guild=guild)
    async def today_cmd(interaction: discord.Interaction):
        ch = scored_channel(bot, interaction)
        day = engine.clock.today()
        drawn = engine.db.get_draw(day)
        if drawn is None:
            await reply(interaction, "Today's games haven't been drawn yet. They're posted at 6:00 AM "
                                     "New York time.", shareable=False)
            return
        names = engine.names()
        posted: dict[str, list[int]] = {}
        for r in engine.db.results_for_day(ch.channel_id, day):
            posted.setdefault(r.game, []).append(r.user_id)
        lines = [f"🎲 **Today's games — {long_date(day)}**", ""]
        if not drawn:
            lines.append("_No games today._")
        for key in drawn:
            g = engine.games[key]
            who = posted.get(key, [])
            status = f"posted by {names.join(who)}" if who else "_nobody yet_"
            link = f" — <{g.url}>" if g.url else ""
            lines.append(f"**{g.name}** ({g.category}){link}\n  ↳ {status}")
        await reply(interaction, "\n".join(lines))

    @tree.command(name="standings", description="The leaderboard for a period, optionally for one game or category",
                  guild=guild)
    @app_commands.describe(period="Which period (default: month)", game="Only this game",
                           category="Only games in this category",
                           date="Any date in the period, YYYY-MM-DD (default: the current one)")
    @app_commands.choices(period=PERIOD_CHOICES,
                          category=[app_commands.Choice(name=c, value=c) for c in CATEGORIES])
    @app_commands.autocomplete(game=game_autocomplete(bot, ready_only=True))
    async def standings_cmd(interaction: discord.Interaction, period: str = DEFAULT_PERIOD,
                            game: str | None = None, category: str | None = None, date: str | None = None):
        ch = scored_channel(bot, interaction)
        if game and category:
            raise UsageError("Choose a game or a category, not both.", "/standings period:week category:LinkedIn")
        day = parse_date_option(date, default_day(period))
        p = period_for(period, day)
        keys, scope = None, ""
        if game:
            g = find_game(bot, game, ready_only=True)
            keys, scope = [g.key], f" · {g.name}"
        elif category:
            keys = [k for k, g in engine.games.items() if g.category == category]
            scope = f" · {category}"
        rows = engine.period_standings(ch.channel_id, p, keys)
        title = f"🏆 **Standings — {p.label}{scope}** (#{ch.name})"
        lines = [title, ""] + standings_lines(rows, engine.names(), engine.games, show_breakdown=game is None)
        await reply(interaction, "\n".join(lines))

    @tree.command(name="score", description="One player's wins by game for a period", guild=guild)
    @app_commands.describe(player="Whose score (default: you)", period="Which period (default: month)",
                           date="Any date in the period, YYYY-MM-DD (default: the current one)")
    @app_commands.choices(period=PERIOD_CHOICES)
    async def score_cmd(interaction: discord.Interaction, player: discord.Member | None = None,
                        period: str = DEFAULT_PERIOD, date: str | None = None):
        ch = scored_channel(bot, interaction)
        member = player or interaction.user
        engine.db.upsert_player(member.id, member.display_name)
        day = parse_date_option(date, default_day(period))
        p = period_for(period, day)
        rows = engine.period_standings(ch.channel_id, p)
        names = Names(engine.db.player_names())
        mine = next((r for r in rows if r.user_id == member.id), None)
        lines = [f"📊 **{names(member.id)} — {p.label}** (#{ch.name})", ""]
        if mine is None:
            lines.append("No wins in this period yet.")
        else:
            rank = 1 + sum(1 for r in rows if r.total > mine.total)
            lines.append(f"**{mine.total}** wins · rank {rank} of {len(rows)}")
            for key, g in engine.games.items():
                if key in mine.by_game:
                    lines.append(f"- {g.name}: {mine.by_game[key]}")
        await reply(interaction, "\n".join(lines))

    @tree.command(name="games", description="Every supported game, its link, and whether it's in the draw",
                  guild=guild)
    async def games_cmd(interaction: discord.Interaction):
        settings = engine.db.game_settings()
        lines = ["🎮 **Games**", ""]
        for category in CATEGORIES:
            members = [g for g in engine.games.values() if g.category == category]
            if not members:
                continue
            lines.append(f"__{category}__")
            for g in members:
                enabled, weight = settings.get(g.key, (False, 0))
                if not g.scoring_ready:
                    status = "🕒 coming soon"
                elif g.key not in engine.verified:
                    status = "⚠️ failing its tests, not in the draw"
                elif enabled and weight > 0:
                    status = f"✅ in the draw (weight {weight})"
                else:
                    status = "⏸️ not in the draw"
                link = f" — <{g.url}>" if g.url else ""
                lines.append(f"- **{g.name}**{link} · {status}")
            lines.append("")
        await reply(interaction, "\n".join(lines).rstrip())

    @tree.command(name="help", description="All commands, or details and an example for one", guild=guild)
    @app_commands.describe(command="Get details and an example for this command")
    @app_commands.choices(command=[app_commands.Choice(name=f"/{k}", value=k) for k in HELP])
    async def help_cmd(interaction: discord.Interaction, command: str | None = None):
        if command is None:
            text = help_overview(include_admin=interaction.user.id == bot.cfg.admin_user_id,
                                 include_simulate=bot.cfg.test_mode)
        else:
            text = HELP[command].render(command)
        await reply(interaction, text)
