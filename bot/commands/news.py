import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.config import (
    CYBER_NEWS_CHANNEL_ID,
    CYBER_NEWS_FEEDS,
    CYBER_NEWS_INTERVAL_MINUTES,
    CYBER_NEWS_MAX_PER_RUN,
)
from bot.services.news_service import CyberNewsService


logger = logging.getLogger("ArchKronosBot.NewsCommands")


class NewsCommands(commands.Cog):
    news = app_commands.Group(
        name="news",
        description="Cybersecurity news and hackathon announcements",
    )

    def __init__(self, bot):
        self.bot = bot
        self.service = CyberNewsService(bot)
        self._last_run = 0.0

    async def cog_load(self):
        await self.service.initialize()
        self.news_worker.start()

    def cog_unload(self):
        self.news_worker.cancel()

    @tasks.loop(minutes=1)
    async def news_worker(self):
        if not CYBER_NEWS_CHANNEL_ID or not CYBER_NEWS_FEEDS:
            return

        now = time.monotonic()
        if now - self._last_run < CYBER_NEWS_INTERVAL_MINUTES * 60:
            return

        self._last_run = now

        try:
            sent = await self.service.publish_new_entries()
            if sent:
                logger.info("Cyber News published %s new item(s).", sent)
        except Exception:
            logger.exception("Unexpected error in the Cyber News worker.")

    @news_worker.before_loop
    async def before_news_worker(self):
        await self.bot.wait_until_ready()

    @news.command(
        name="status",
        description="Display the Cyber News automation status",
    )
    async def status(self, interaction: discord.Interaction):
        enabled = bool(CYBER_NEWS_CHANNEL_ID and CYBER_NEWS_FEEDS)

        channel_text = (
            f"<#{CYBER_NEWS_CHANNEL_ID}>"
            if CYBER_NEWS_CHANNEL_ID
            else "Not configured"
        )

        embed = discord.Embed(
            title="ARCHKRONOS — CYBER NEWS",
            color=discord.Color.green() if enabled else discord.Color.orange(),
            description=(
                "Automatic publishing is enabled."
                if enabled
                else "Automatic publishing is disabled until a channel and feed URLs are configured."
            ),
        )
        embed.add_field(name="Destination", value=channel_text, inline=True)
        embed.add_field(name="Configured feeds", value=str(len(CYBER_NEWS_FEEDS)), inline=True)
        embed.add_field(
            name="Check interval",
            value=f"{CYBER_NEWS_INTERVAL_MINUTES} minutes",
            inline=True,
        )
        embed.add_field(
            name="Maximum per run",
            value=str(CYBER_NEWS_MAX_PER_RUN),
            inline=True,
        )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @news.command(
        name="run",
        description="Run a Cyber News check now (server managers only)",
    )
    async def run_now(self, interaction: discord.Interaction):
        if interaction.guild is None:
            await interaction.response.send_message(
                "This command must be used in a server.",
                ephemeral=True,
            )
            return

        if not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message(
                "Only members with Manage Server permission can run this check.",
                ephemeral=True,
            )
            return

        if not CYBER_NEWS_CHANNEL_ID or not CYBER_NEWS_FEEDS:
            await interaction.response.send_message(
                "Cyber News is not configured yet. Set CYBER_NEWS_CHANNEL_ID and CYBER_NEWS_FEEDS in the hosting environment.",
                ephemeral=True,
            )
            return

        await interaction.response.defer(ephemeral=True)

        try:
            sent = await self.service.publish_new_entries()
        except Exception:
            logger.exception("Manual Cyber News run failed.")
            await interaction.followup.send(
                "The news check failed. Review the hosting console for details.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            f"Cyber News check completed. Published {sent} new item(s).",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(NewsCommands(bot))
