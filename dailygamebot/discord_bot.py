"""The Discord client: message intake, slash commands, and the scheduler."""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import AsyncIterator

import discord
from discord import app_commands

from .backup import backup_database
from .commands import admin, player, simulate
from .commands.common import UsageError
from .config import Config
from .db import Database
from .engine import Engine, IncomingMessage, ScoredChannel
from .games import Game
from .reports import split_message
from .timeutil import Clock

log = logging.getLogger(__name__)

TICK_SECONDS = 5
NO_MENTIONS = discord.AllowedMentions.none()


def to_incoming(message: discord.Message) -> IncomingMessage:
    return IncomingMessage(
        id=message.id,
        channel_id=message.channel.id,
        author_id=message.author.id,
        author_name=message.author.display_name,
        author_is_bot=message.author.bot,
        created_at=message.created_at,
        content=message.content or "",
    )


class DiscordGateway:
    """The engine's view of Discord."""

    def __init__(self, client: discord.Client, alert_channel_id: int | None):
        self.client = client
        self.alert_channel_id = alert_channel_id

    async def channel(self, channel_id: int):
        return self.client.get_channel(channel_id) or await self.client.fetch_channel(channel_id)

    async def history(self, channel_id: int, after: datetime, before: datetime) -> AsyncIterator[IncomingMessage]:
        ch = await self.channel(channel_id)
        async for message in ch.history(limit=None, after=after, before=before, oldest_first=True):
            yield to_incoming(message)

    async def send(self, channel_id: int, text: str) -> int:
        ch = await self.channel(channel_id)
        sent = [await ch.send(chunk, allowed_mentions=NO_MENTIONS, suppress_embeds=True)
                for chunk in split_message(text)]
        return sent[0].id

    async def pin(self, channel_id: int, message_id: int, pinned: bool = True) -> bool:
        ch = await self.channel(channel_id)
        message = ch.get_partial_message(message_id)
        try:
            await (message.pin() if pinned else message.unpin())
        except discord.NotFound:
            return False
        return True

    async def react(self, channel_id: int, message_id: int, emoji: str, add: bool = True) -> None:
        ch = await self.channel(channel_id)
        message = ch.get_partial_message(message_id)
        if add:
            await message.add_reaction(emoji)
        else:
            await message.remove_reaction(emoji, self.client.user)

    async def alert(self, text: str) -> None:
        log.warning("ALERT: %s", text)
        if self.alert_channel_id:
            await self.send(self.alert_channel_id, text)


class DailyGameBot(discord.Client):
    def __init__(self, cfg: Config, db: Database, games: dict[str, Game], clock: Clock):
        intents = discord.Intents.default()
        intents.message_content = True
        super().__init__(intents=intents, allowed_mentions=NO_MENTIONS)
        self.cfg = cfg
        self.tree = app_commands.CommandTree(self)
        self.tree.on_error = self.on_command_error
        self.gateway = DiscordGateway(self, cfg.alert_channel_id)
        self.engine = Engine(
            db, games, clock, self.gateway,
            [ScoredChannel(cid, label) for label, cid in cfg.scored_channels],
            first_day=cfg.first_day,
            backup=lambda day: backup_database(cfg.database_path, cfg.backup_dir, day, cfg.backup_keep_days),
        )
        self._scheduler: asyncio.Task | None = None

    async def setup_hook(self) -> None:
        guild = discord.Object(id=self.cfg.guild_id)
        player.register(self, self.tree, guild)
        admin.register(self, self.tree, guild)
        if self.cfg.test_mode:
            simulate.register(self, self.tree, guild)
        synced = await self.tree.sync(guild=guild)
        log.info("synced %d slash commands to guild %s", len(synced), self.cfg.guild_id)
        self._scheduler = asyncio.create_task(self.scheduler())

    async def on_ready(self) -> None:
        log.info("connected as %s (test mode: %s)", self.user, self.cfg.test_mode)
        # Reread today's messages on every (re)connect, in case some were missed (INT-10).
        self.engine.today_reread = None

    async def scheduler(self) -> None:
        await self.wait_until_ready()
        while not self.is_closed():
            try:
                await self.engine.tick()
            except Exception:  # noqa: BLE001 - the loop must keep running
                log.exception("scheduler tick failed")
            await asyncio.sleep(TICK_SECONDS)

    async def on_message(self, message: discord.Message) -> None:
        if message.type is discord.MessageType.pins_add and message.author.id == self.user.id:
            # Discord's "pinned a message to this channel" notice for the bot's own pin (RPT-7).
            try:
                await message.delete()
            except discord.HTTPException:
                log.warning("couldn't delete the pin notice", exc_info=True)
            return
        if message.guild is None or message.author.bot:
            return
        if message.channel.id not in self.engine.channel_ids:
            return
        try:
            await self.engine.handle_message(to_incoming(message))
        except Exception:  # noqa: BLE001
            log.exception("handling message %s failed", message.id)

    async def on_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, UsageError):
            text = f"⚠️ {error}"
        elif isinstance(error, app_commands.TransformerError):
            text = f"⚠️ I couldn't understand `{error.value}`. Try `/help` for examples."
        else:
            log.error("command failed", exc_info=error)
            text = "⚠️ Something went wrong running that command. The admin has been told."
            await self.engine._alert(f"⚠️ /{interaction.command.qualified_name if interaction.command else '?'} "
                                     f"failed: `{getattr(error, 'original', error)!r}`")
        try:
            if interaction.response.is_done():
                await interaction.followup.send(text, ephemeral=True, allowed_mentions=NO_MENTIONS)
            else:
                await interaction.response.send_message(text, ephemeral=True, allowed_mentions=NO_MENTIONS)
        except discord.HTTPException:
            log.warning("couldn't send error reply", exc_info=True)
