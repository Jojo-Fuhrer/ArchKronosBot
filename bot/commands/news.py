import logging
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from bot.config import (
    NEWS_CHANNEL_ID,
    NEWS_FEEDS_BY_CATEGORY,
    NEWS_INTERVAL_MINUTES,
    NEWS_MAX_PER_RUN,
)
from bot.services.news_service import NewsService


logger = logging.getLogger("ArchKronosBot.NewsCommands")


class NewsCommands(commands.Cog):
    news = app_commands.Group(
        name="news",
        description="Cybersecurity, innovation and hackathon news",
    )

    def __init__(self, bot):
        self.bot = bot
        self.service = NewsService(bot)
        # Do not run automatically immediately after every restart.
        # A moderator can trigger the first check manually.
        self._last_run = time.monotonic()
        self._has_run = False

    async def cog_load(self):
        await self.service.initialize()
        self.news_worker.start()

    def cog_unload(self):
        self.news_worker.cancel()

    @tasks.loop(minutes=1)
    async def news_worker(self):
        configured_feed_count = sum(
            len(urls) for _, urls in NEWS_FEEDS_BY_CATEGORY
        )
        if not NEWS_CHANNEL_ID or configured_feed_count == 0:
            return

        now = time.monotonic()
        if now - self._last_run < NEWS_INTERVAL_MINUTES * 60:
            return

        self._last_run = now
        self._has_run = True

        try:
            sent = await self.service.publish_new_entries()
            if sent:
                logger.info("Community News published %s new item(s).", sent)
        except Exception:
            logger.exception("Unexpected error in the Community News worker.")

    @news_worker.before_loop
    async def before_news_worker(self):
        await self.bot.wait_until_ready()

    @news.command(
        name="status",
        description="Display the news and hackathons automation status",
    )
    async def status(self, interaction: discord.Interaction):
        feed_counts = {
            category: len(urls)
            for category, urls in NEWS_FEEDS_BY_CATEGORY
        }
        total_feeds = sum(feed_counts.values())
        enabled = bool(NEWS_CHANNEL_ID and total_feeds)

        channel_text = (
            f"<#{NEWS_CHANNEL_ID}>"
            if NEWS_CHANNEL_ID
            else "Not configured"
        )

        embed = discord.Embed(
            title="ARCHKRONOS — COMMUNITY NEWS",
            color=discord.Color.green() if enabled else discord.Color.orange(),
            description=(
                "Automatic publishing is enabled."
                if enabled
                else "Publishing is disabled until a destination channel and at least one feed are configured."
            ),
        )
        embed.add_field(name="Destination", value=channel_text, inline=False)
        embed.add_field(
            name="Cybersecurity feeds",
            value=str(feed_counts.get("cybersecurity", 0)),
            inline=True,
        )
        embed.add_field(
            name="Innovation feeds",
            value=str(feed_counts.get("innovation", 0)),
            inline=True,
        )
        embed.add_field(
            name="Hackathon feeds",
            value=str(feed_counts.get("hackathons", 0)),
            inline=True,
        )
        embed.add_field(
            name="Check interval",
            value=f"{NEWS_INTERVAL_MINUTES} minutes",
            inline=True,
        )
        embed.add_field(
            name="Maximum per run",
            value=str(NEWS_MAX_PER_RUN),
            inline=True,
        )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @news.command(
        name="run",
        description="Run a community news check now (server managers only)",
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

        configured_feed_count = sum(
            len(urls) for _, urls in NEWS_FEEDS_BY_CATEGORY
        )
        if not NEWS_CHANNEL_ID or configured_feed_count == 0:
            await interaction.response.send_message(
                "Community News is not configured yet. Set NEWS_CHANNEL_ID and at least one category feed in the hosting environment.",
                ephemeral=True,
            )
            return

        now = time.monotonic()
        elapsed = now - self._last_run

        if self._has_run and elapsed < NEWS_INTERVAL_MINUTES * 60:
            remaining_seconds = int(NEWS_INTERVAL_MINUTES * 60 - elapsed)
            remaining_minutes = max(1, (remaining_seconds + 59) // 60)
            await interaction.response.send_message(
                (
                    "A news check has already run during this interval. "
                    f"Try again in approximately {remaining_minutes} minute(s)."
                ),
                ephemeral=True,
            )
            return

        # Share the same interval gate with the scheduled worker so a
        # manual run cannot be followed by an immediate automatic run.
        self._last_run = now
        self._has_run = True

        await interaction.response.defer(ephemeral=True)

        try:
            sent = await self.service.publish_new_entries()
        except Exception:
            logger.exception("Manual Community News run failed.")
            await interaction.followup.send(
                "The news check failed. Review the hosting console for details.",
                ephemeral=True,
            )
            return

        await interaction.followup.send(
            f"Community News check completed. Published {sent} new item(s).",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(NewsCommands(bot))
