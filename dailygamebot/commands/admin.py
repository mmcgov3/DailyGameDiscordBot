"""Admin commands, accepted only from the admin's user ID (ADM-1)."""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

import discord
from discord import app_commands

from ..engine import RescorePlan
from ..timeutil import NY
from .common import UsageError, find_game, game_autocomplete, parse_date_option, reply, require_admin, scored_channel

if TYPE_CHECKING:
    from ..discord_bot import DailyGameBot


def register(bot: "DailyGameBot", tree: app_commands.CommandTree, guild: discord.abc.Snowflake) -> None:
    engine = bot.engine
    group = app_commands.Group(name="admin", description="Admin tools", guild_ids=[guild.id])

    @group.command(name="weight", description="View or change a game's draw weight (0–10)")
    @app_commands.describe(game="The game", value="New weight, 0–10. Leave out to view.")
    @app_commands.autocomplete(game=game_autocomplete(bot, ready_only=False))
    async def weight(interaction: discord.Interaction, game: str,
                     value: app_commands.Range[int, 0, 10] | None = None):
        require_admin(bot, interaction)
        g = find_game(bot, game)
        _, old = engine.db.game_settings()[g.key]
        if value is None:
            await reply(interaction, f"**{g.name}** has weight **{old}**.", shareable=False)
            return
        engine.db.set_weight(g.key, value)
        engine.db.log_change(interaction.user.id, "weight", g.key, old, value)
        await reply(interaction, f"**{g.name}** weight: {old} → **{value}**. Applies from the next draw.",
                    shareable=False)

    @group.command(name="game", description="Turn a game on or off for future draws")
    @app_commands.describe(game="The game", state="On or off")
    @app_commands.choices(state=[app_commands.Choice(name="on", value="on"),
                                 app_commands.Choice(name="off", value="off")])
    @app_commands.autocomplete(game=game_autocomplete(bot, ready_only=False))
    async def game_toggle(interaction: discord.Interaction, game: str, state: str):
        require_admin(bot, interaction)
        g = find_game(bot, game)
        enabled = state == "on"
        if enabled and not g.scoring_ready:
            raise UsageError(f"**{g.name}** is coming soon: its scoring rules aren't written yet.")
        if enabled and g.key not in engine.verified:
            raise UsageError(f"**{g.name}** fails its sample share texts: {'; '.join(g.self_test())}")
        old, _ = engine.db.game_settings()[g.key]
        engine.db.set_enabled(g.key, enabled)
        engine.db.log_change(interaction.user.id, "game", g.key, "on" if old else "off", state)
        await reply(interaction, f"**{g.name}** is now **{state}** for future draws.", shareable=False)

    @group.command(name="correct", description="Fix or void one recorded result in this channel")
    @app_commands.describe(game="The game", player="Whose result",
                           score="Corrected score, e.g. 3/6, 5694 or 1:23 (including any penalty)",
                           void="Set True to void the result instead", date="YYYY-MM-DD (default: yesterday)")
    @app_commands.autocomplete(game=game_autocomplete(bot, ready_only=True))
    async def correct(interaction: discord.Interaction, game: str, player: discord.Member,
                      score: str | None = None, void: bool = False, date: str | None = None):
        require_admin(bot, interaction)
        ch = scored_channel(bot, interaction)
        g = find_game(bot, game, ready_only=True)
        day = parse_date_option(date, engine.clock.today() - timedelta(days=1))
        if bool(score) == bool(void):
            raise UsageError("Give either a corrected `score` or `void:True`.",
                             f"/admin correct game:{g.name} player:@someone score:{g.correction_example}")
        drawn = engine.db.get_draw(day) or []
        if g.key not in drawn:
            raise UsageError(f"{g.name} wasn't one of the games on {day}.")
        engine.db.upsert_player(player.id, player.display_name)
        await interaction.response.defer(ephemeral=True, thinking=True)  # REL-7
        try:
            summary = await engine.correct(interaction.user.id, ch.channel_id, day, g, player.id, score, void)
        except ValueError as exc:
            raise UsageError(str(exc)) from None
        await reply(interaction, f"✏️ {summary}", shareable=False)

    @group.command(name="rescore", description="Reread and rescore a past day in this channel")
    @app_commands.describe(date="YYYY-MM-DD")
    async def rescore(interaction: discord.Interaction, date: str):
        require_admin(bot, interaction)
        ch = scored_channel(bot, interaction)
        day = parse_date_option(date, engine.clock.today() - timedelta(days=1))
        if day >= engine.clock.today():
            raise UsageError("Only finished days can be rescored.",
                             f"/admin rescore date:{(engine.clock.today() - timedelta(days=1)).isoformat()}")
        if not engine.db.get_draw(day):
            raise UsageError(f"No games were drawn on {day}, so there's nothing to rescore.")
        await interaction.response.defer(ephemeral=True, thinking=True)  # REL-7: rereading can be slow
        plan = await engine.preview_rescore(ch.channel_id, day)
        await reply(interaction, describe_plan(bot, plan), view=ConfirmRescore(bot, plan, interaction.user.id))

    @group.command(name="popularity", description="Average players per day drawn, per game, in this channel")
    async def popularity(interaction: discord.Interaction):
        require_admin(bot, interaction)
        ch = scored_channel(bot, interaction)
        stats = engine.db.players_per_drawn_day(ch.channel_id, engine.clock.today())
        settings = engine.db.game_settings()
        rows = []
        for key, g in engine.games.items():
            if not g.scoring_ready:
                continue
            days, players = stats.get(key, (0, 0))
            avg = players / days if days else 0.0
            rows.append((avg, g.name, days, settings[key][1]))
        rows.sort(key=lambda r: (-r[0], r[1]))
        lines = [f"📈 **Popularity** (#{ch.name})", "", "```",
                 f"{'Game':<12}{'Avg players':>12}{'Days drawn':>12}{'Weight':>8}"]
        lines += [f"{name:<12}{avg:>12.2f}{days:>12}{w:>8}" for avg, name, days, w in rows]
        lines.append("```")
        await reply(interaction, "\n".join(lines), shareable=False)

    @group.command(name="status", description="Uptime, last scored day, next draw and last backup")
    async def status(interaction: discord.Interaction):
        require_admin(bot, interaction)
        uptime = timedelta(seconds=int(time.time() - engine.status.started_at))
        now = engine.clock.now()
        next_draw = engine.next_draw_at()
        last_backup = engine.db.get_meta("last_backup_at") or "never"
        lines = [
            "🩺 **Status**",
            f"- Uptime: {uptime}",
            f"- Bot time: {now.astimezone(NY):%Y-%m-%d %H:%M:%S %Z}"
            + (f" (simulated, offset {engine.clock.offset})" if engine.clock.offset else ""),
            f"- Last scored day: {engine.db.last_scored_day() or 'none yet'}",
            f"- Last closed day: {engine.last_closed_day() or 'none yet'}",
            f"- First day: {engine.first_day}",
            f"- Next draw: {next_draw.astimezone(NY):%Y-%m-%d %H:%M %Z} (in {_until(next_draw, now)})",
            f"- Last backup: {last_backup}",
            f"- Games in the draw: {', '.join(engine.games[k].name for k in engine.eligible()) or 'none'}",
            f"- Players: {engine.db.player_count()}",
        ]
        if engine.status.last_error:
            lines.append(f"- Last error: `{engine.status.last_error}`")
        await reply(interaction, "\n".join(lines), shareable=False)

    tree.add_command(group)


def _until(target: datetime, now: datetime) -> str:
    seconds = max(0, int((target - now).total_seconds()))
    return f"{seconds // 3600}h {seconds % 3600 // 60}m"


def describe_plan(bot: "DailyGameBot", plan: RescorePlan) -> str:
    engine = bot.engine
    names = engine.names()
    lines = [f"🔁 **Rescore preview — {plan.day}**", ""]
    if plan.new_results:
        lines.append("**Results found that weren't recorded:**")
        for c in plan.new_results:
            lines.append(f"- {c.game.name}: {names(c.user_id)} {c.game.format(c.result)}")
    if plan.replaced:
        lines.append("**Earlier posts that replace a recorded result:**")
        for old, c in plan.replaced:
            lines.append(f"- {c.game.name}: {names(c.user_id)} {old.display} → {c.game.format(c.result)}")
    if not plan.new_results and not plan.replaced:
        lines.append("No new results found in the channel history.")
    lines += ["", "**Winners:**"]
    new = plan.new_wins
    for key in engine.db.get_draw(plan.day) or []:
        before = sorted(plan.old_wins.get(key, []))
        after = sorted(new.get(key, []))
        mark = "" if before == after else "  ← changes"
        lines.append(f"- {engine.games[key].name}: {names.join(after) if after else 'nobody'}"
                     + (f" (was {names.join(before) if before else 'nobody'})" if mark else "") + mark)
    lines += ["", "Save these changes?"]
    return "\n".join(lines)


class ConfirmRescore(discord.ui.View):
    def __init__(self, bot: "DailyGameBot", plan: RescorePlan, admin_id: int):
        super().__init__(timeout=600)
        self.bot, self.plan, self.admin_id = bot, plan, admin_id

    async def interaction_check(self, interaction: discord.Interaction) -> bool:
        return interaction.user.id == self.admin_id == self.bot.cfg.admin_user_id

    @discord.ui.button(label="Save", style=discord.ButtonStyle.success)
    async def save(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(view=None)
        await self.bot.engine.apply_rescore(interaction.user.id, self.plan)
        await interaction.followup.send(f"✅ Rescored {self.plan.day}.", ephemeral=True)
        self.stop()

    @discord.ui.button(label="Cancel", style=discord.ButtonStyle.secondary)
    async def cancel(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.edit_message(view=None)
        await interaction.followup.send("Cancelled. Nothing was changed.", ephemeral=True)
        self.stop()
