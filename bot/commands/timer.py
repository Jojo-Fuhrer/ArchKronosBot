
from datetime import datetime, timedelta, timezone

import aiosqlite
import discord

from discord import app_commands
from discord.ext import commands

from bot.database.connection import DATABASE_PATH


class TimerCommands(commands.Cog):

    timer = app_commands.Group(
        name="timer",
        description="Manage personal timers",
    )

    def __init__(self, bot):
        self.bot = bot

    @timer.command(
        name="start",
        description="Start a personal timer",
    )
    @app_commands.describe(
        minutes="Timer duration in minutes (1 to 43200)",
        label="Timer name or description",
    )
    async def start(
        self,
        interaction: discord.Interaction,
        minutes: app_commands.Range[int, 1, 43200],
        label: str = "Focus session",
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                "This command must be used in a server.",
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT discord_id
                FROM team_members
                WHERE discord_id = ?
                """,
                (str(interaction.user.id),),
            )

            member = await cursor.fetchone()

            if member is None:
                await interaction.response.send_message(
                    "Register first using `/team register`.",
                    ephemeral=True,
                )
                return

            if not label.strip() or len(label.strip()) > 100:
                await interaction.response.send_message(
                    "Timer label must contain between 1 and 100 characters.",
                    ephemeral=True,
                )
                return

            scheduled_time = (
                datetime.now(timezone.utc)
                + timedelta(minutes=minutes)
            ).strftime("%Y-%m-%d %H:%M:%S")

            timer_message = (
                f"⏱ TIMER COMPLETE — {label.strip()}"
            )

            cursor = await database.execute(
                """
                INSERT INTO reminders (
                    discord_id,
                    message,
                    remind_at
                )
                VALUES (?, ?, ?)
                """,
                (
                    str(interaction.user.id),
                    timer_message,
                    scheduled_time,
                ),
            )

            timer_id = cursor.lastrowid

            await database.commit()

        embed = discord.Embed(
            title="ARCHKRONOS - TIMER STARTED",
            description=f"**{label.strip()}**",
            color=discord.Color.dark_red(),
        )

        embed.add_field(
            name="Timer ID",
            value=f"`{timer_id}`",
            inline=True,
        )

        embed.add_field(
            name="Duration",
            value=f"{minutes} minutes",
            inline=True,
        )

        embed.add_field(
            name="Notification",
            value=f"{scheduled_time} UTC",
            inline=False,
        )

        embed.set_footer(
            text="ArchKronos | Four Minds. One Objective."
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(TimerCommands(bot))
