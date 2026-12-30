
import aiosqlite
import discord

from discord import app_commands
from discord.ext import commands

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


class LanguageCommands(commands.Cog):

    language = app_commands.Group(
        name="language",
        description="Manage your language preferences",
    )

    def __init__(self, bot):
        self.bot = bot

    @language.command(
        name="set",
        description="Set your preferred language",
    )
    @app_commands.describe(
        language="Choose your preferred language",
    )
    @app_commands.choices(
        language=[
            app_commands.Choice(name="Français", value="fr"),
            app_commands.Choice(name="English", value="en"),
        ]
    )
    async def set_language(
        self,
        interaction: discord.Interaction,
        language: app_commands.Choice[str],
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                "This command must be used in a server.",
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            await database.execute(
                """
                INSERT INTO user_preferences (
                    discord_id,
                    language
                )
                VALUES (?, ?)
                ON CONFLICT(discord_id)
                DO UPDATE SET
                    language = excluded.language,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    str(interaction.user.id),
                    language.value,
                ),
            )

            await database.commit()

        messages = {
            "fr": "Ta langue préférée est maintenant le français.",
            "en": "Your preferred language is now English.",
        }

        await interaction.response.send_message(
            messages[language.value],
            ephemeral=True,
        )

    @language.command(
        name="get",
        description="Display your current language preference",
    )
    async def get_language(
        self,
        interaction: discord.Interaction,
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
                SELECT language
                FROM user_preferences
                WHERE discord_id = ?
                """,
                (str(interaction.user.id),),
            )

            row = await cursor.fetchone()

        selected_language = (
            row[0] if row else DEFAULT_LANGUAGE
        )

        language_names = {
            "fr": "Français",
            "en": "English",
        }

        await interaction.response.send_message(
            f"Your current language preference: "
            f"**{language_names[selected_language]}**",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(LanguageCommands(bot))
