import logging

import discord
from discord import app_commands
from discord.ext import commands

from bot.config import DISCORD_TOKEN, GUILD_ID
from bot.database.connection import initialize_database
from bot.utils.i18n import get_user_language


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("ArchKronosBot")


MESSAGES = {
    "fr": {
        "ping": "Pong ! ArchKronosBot est opérationnel.",
        "help_title": "ARCHKRONOS - CENTRE DE COMMANDE",
        "help_text": (
            "**Commandes disponibles :**\n\n"
            "\`/ping\` - Vérifier le fonctionnement du bot.\n"
            "\`/help\` - Afficher cette aide.\n"
            "\`/team\` - Gestion de l'équipe.\n"
            "\`/ctf\` - Gestion des compétitions CTF.\n"
            "\`/challenge\` - Gestion des challenges.\n"
            "\`/flag\` - Gestion et validation des flags.\n"
            "\`/score\` - Consulter les scores.\n"
            "\`/leaderboard\` - Afficher le classement.\n"
            "\`/stats\` - Statistiques de l'équipe.\n"
            "\`/note\` - Notes techniques.\n"
            "\`/writeup\` - Comptes rendus CTF.\n"
            "\`/resource\` - Ressources techniques.\n"
            "\`/todo\` - Gestion des tâches.\n"
            "\`/remind\` - Gestion des rappels.\n"
            "\`/language\` - Préférences linguistiques.\n"
            "\`/timer\` - Chronomètre personnel.\n"
            "\`/news\` - Actualités cyber, innovation et hackathons."
        ),
    },

    "en": {
        "ping": "Pong! ArchKronosBot is operational.",
        "help_title": "ARCHKRONOS - COMMAND CENTER",
        "help_text": (
            "**Available commands:**\n\n"
            "\`/ping\` - Check bot availability.\n"
            "\`/help\` - Display this help menu.\n"
            "\`/team\` - Team management.\n"
            "\`/ctf\` - CTF competition management.\n"
            "\`/challenge\` - Challenge management.\n"
            "\`/flag\` - Flag management and validation.\n"
            "\`/score\` - Check scores.\n"
            "\`/leaderboard\` - Display the leaderboard.\n"
            "\`/stats\` - Team statistics.\n"
            "\`/note\` - Technical notes.\n"
            "\`/writeup\` - CTF writeups.\n"
            "\`/resource\` - Technical resources.\n"
            "\`/todo\` - Task management.\n"
            "\`/remind\` - Reminder management.\n"
            "\`/language\` - Language preferences.\n"
            "\`/timer\` - Personal timer.\n"
            "\`/news\` - Cybersecurity, innovation and hackathon news."
        ),
    },
}


class ArchKronosBot(commands.Bot):

    def __init__(self):
        super().__init__(
            command_prefix="!",
            intents=discord.Intents.default(),
            help_command=None,
        )

    async def setup_hook(self):

        logger.info("Initializing database...")
        await initialize_database()
        logger.info("Database initialized successfully.")

        logger.info("Loading command modules...")

        modules = [
            ("bot.commands.team", "Team"),
            ("bot.commands.ctf", "CTF"),
            ("bot.commands.challenge", "Challenge"),
            ("bot.commands.flags", "Flag"),
            ("bot.commands.scoring", "Scoring"),
            ("bot.commands.knowledge", "Knowledge Base"),
            ("bot.commands.utility", "Utility"),
            ("bot.commands.preferences", "Preferences"),
            ("bot.commands.timer", "Timer"),
            ("bot.commands.news", "Community News"),
        ]

        for extension, module_name in modules:
            await self.load_extension(extension)
            logger.info("%s module loaded.", module_name)

        logger.info("Synchronizing slash commands...")

        if GUILD_ID:
            guild = discord.Object(id=GUILD_ID)
            self.tree.copy_global_to(guild=guild)

            synced = await self.tree.sync(guild=guild)

            logger.info(
                "Guild commands synchronized: %s",
                len(synced),
            )
        else:
            synced = await self.tree.sync()

            logger.info(
                "Global commands synchronized: %s",
                len(synced),
            )

    async def on_ready(self):

        logger.info(
            "Connected as %s (%s)",
            self.user,
            self.user.id,
        )

        activity = discord.Activity(
            type=discord.ActivityType.watching,
            name="CTF | Innovation | Community",
        )

        await self.change_presence(
            status=discord.Status.online,
            activity=activity,
        )


bot = ArchKronosBot()


@bot.tree.command(
    name="ping",
    description="Check whether ArchKronosBot is online",
)
async def ping(interaction: discord.Interaction):

    language = await get_user_language(interaction.user.id)
    latency = round(bot.latency * 1000)

    messages = {
        "fr": "Pong ! ArchKronosBot est opérationnel.",
        "en": "Pong! ArchKronosBot is operational.",
    }

    await interaction.response.send_message(
        f"ARCHKRONOS\n"
        f"{messages.get(language, messages['fr'])}\n"
        f"Latency: {latency} ms",
        ephemeral=True,
    )


@bot.tree.command(
    name="help",
    description="Display bot commands / Afficher les commandes",
)
@app_commands.describe(
    language="Choose language / Choisir la langue"
)
@app_commands.choices(
    language=[
        app_commands.Choice(name="Français", value="fr"),
        app_commands.Choice(name="English", value="en"),
    ]
)
async def help_command(
    interaction: discord.Interaction,
    language: app_commands.Choice[str] | None = None,
):

    selected_language = (
        language.value
        if language
        else await get_user_language(interaction.user.id)
    )

    embed = discord.Embed(
        title=MESSAGES[selected_language]["help_title"],
        description=MESSAGES[selected_language]["help_text"],
        color=discord.Color.dark_red(),
    )

    embed.set_footer(
        text="ArchKronos | Four Minds. One Objective."
    )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True,
    )


def main():

    logger.info("Starting ArchKronosBot...")
    bot.run(DISCORD_TOKEN)


if __name__ == "__main__":
    main()
