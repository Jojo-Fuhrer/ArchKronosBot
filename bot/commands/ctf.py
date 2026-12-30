import discord
import aiosqlite

from discord import app_commands
from discord.ext import commands

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


MANAGEMENT_ROLES = {"founder", "leader"}

MESSAGES = {
    "fr": {
        "no_permission": "Cette commande est réservée aux Founder et Team Leader.",
        "guild_only": "Cette commande doit être utilisée sur le serveur.",
        "not_registered": "Tu dois d'abord créer ton profil avec `/team register`.",
        "created": "Compétition créée avec succès !",
        "not_found": "Compétition introuvable.",
        "started": "Compétition démarrée !",
        "ended": "Compétition terminée !",
        "already_started": "Cette compétition est déjà démarrée.",
        "cannot_start": "Cette compétition ne peut pas être démarrée.",
        "already_ended": "Cette compétition est déjà terminée.",
        "invalid_url": "Lien invalide. Utilise une adresse commençant par https:// ou http://.",
        "empty_list": "Aucune compétition enregistrée.",
    },
    "en": {
        "no_permission": "This command is restricted to Founders and Team Leaders.",
        "guild_only": "This command must be used in the server.",
        "not_registered": "Register first with `/team register`.",
        "created": "Competition created successfully!",
        "not_found": "Competition not found.",
        "started": "Competition started!",
        "ended": "Competition finished!",
        "already_started": "This competition has already started.",
        "cannot_start": "This competition cannot be started.",
        "already_ended": "This competition has already finished.",
        "invalid_url": "Invalid URL. Use an address starting with https:// or http://.",
        "empty_list": "No competitions registered.",
    },
}


def message(key: str) -> str:
    language = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in MESSAGES else "fr"
    return MESSAGES[language][key]


def status_label(status: str) -> str:
    labels = {
        "planned": "Planifiée",
        "active": "En cours",
        "finished": "Terminée",
        "cancelled": "Annulée",
    }

    if DEFAULT_LANGUAGE == "en":
        labels = {
            "planned": "Planned",
            "active": "Active",
            "finished": "Finished",
            "cancelled": "Cancelled",
        }

    return labels.get(status, status)


class CTFCommands(commands.Cog):

    ctf = app_commands.Group(
        name="ctf",
        description="ArchKronos CTF competition management",
    )

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def check_manager(self, interaction: discord.Interaction) -> bool:

        if interaction.guild is None:
            await interaction.response.send_message(
                message("guild_only"),
                ephemeral=True,
            )
            return False

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT role
                FROM team_members
                WHERE discord_id = ?
                """,
                (str(interaction.user.id),),
            )

            row = await cursor.fetchone()

        if row is None:
            await interaction.response.send_message(
                message("not_registered"),
                ephemeral=True,
            )
            return False

        if row[0] not in MANAGEMENT_ROLES:
            await interaction.response.send_message(
                message("no_permission"),
                ephemeral=True,
            )
            return False

        return True

    @ctf.command(
        name="create",
        description="Create a new CTF competition",
    )
    @app_commands.describe(
        name="Competition name",
        platform="Competition platform or organizer",
        url="Competition website",
    )
    async def create(
        self,
        interaction: discord.Interaction,
        name: str,
        platform: str = "",
        url: str = "",
    ):

        if not await self.check_manager(interaction):
            return

        name = name.strip()
        platform = platform.strip()
        url = url.strip()

        if not name or len(name) > 100:
            await interaction.response.send_message(
                "Le nom doit contenir entre 1 et 100 caractères.",
                ephemeral=True,
            )
            return

        if len(platform) > 100:
            await interaction.response.send_message(
                "Le nom de la plateforme est trop long.",
                ephemeral=True,
            )
            return

        if url and not (
            url.startswith("https://") or url.startswith("http://")
        ):
            await interaction.response.send_message(
                message("invalid_url"),
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                INSERT INTO ctf_events (
                    name,
                    platform,
                    url,
                    status,
                    created_by
                )
                VALUES (?, ?, ?, 'planned', ?)
                """,
                (
                    name,
                    platform,
                    url,
                    str(interaction.user.id),
                ),
            )

            ctf_id = cursor.lastrowid
            await database.commit()

        embed = discord.Embed(
            title="♛ ARCHKRONOS — CTF CREATED",
            description=f"**{name}**",
            color=discord.Color.dark_red(),
        )

        embed.add_field(
            name="ID",
            value=f"`{ctf_id}`",
            inline=True,
        )

        embed.add_field(
            name="Status",
            value=status_label("planned"),
            inline=True,
        )

        if platform:
            embed.add_field(
                name="Platform",
                value=platform,
                inline=True,
            )

        if url:
            embed.add_field(
                name="Website",
                value=url,
                inline=False,
            )

        embed.set_footer(
            text="ArchKronos | Four Minds. One Objective."
        )

        await interaction.response.send_message(
            content=message("created"),
            embed=embed,
            ephemeral=True,
        )

    @ctf.command(
        name="list",
        description="List registered CTF competitions",
    )
    @app_commands.describe(
        status="Filter competitions by status",
    )
    @app_commands.choices(
        status=[
            app_commands.Choice(name="All / Toutes", value="all"),
            app_commands.Choice(name="Planned / Planifiées", value="planned"),
            app_commands.Choice(name="Active / En cours", value="active"),
            app_commands.Choice(name="Finished / Terminées", value="finished"),
            app_commands.Choice(name="Cancelled / Annulées", value="cancelled"),
        ]
    )
    async def list_events(
        self,
        interaction: discord.Interaction,
        status: app_commands.Choice[str] | None = None,
    ):

        selected_status = status.value if status else "all"

        async with aiosqlite.connect(DATABASE_PATH) as database:

            if selected_status == "all":
                cursor = await database.execute(
                    """
                    SELECT id, name, platform, status
                    FROM ctf_events
                    ORDER BY id DESC
                    LIMIT 20
                    """
                )
            else:
                cursor = await database.execute(
                    """
                    SELECT id, name, platform, status
                    FROM ctf_events
                    WHERE status = ?
                    ORDER BY id DESC
                    LIMIT 20
                    """,
                    (selected_status,),
                )

            events = await cursor.fetchall()

        if not events:
            await interaction.response.send_message(
                message("empty_list"),
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="♛ ARCHKRONOS — CTF OPERATIONS",
            color=discord.Color.dark_red(),
        )

        for event_id, name, platform, event_status in events:

            embed.add_field(
                name=f"#{event_id} — {name}",
                value=(
                    f"**Status:** {status_label(event_status)}\n"
                    f"**Platform:** {platform or 'Non renseignée'}"
                ),
                inline=False,
            )

        embed.set_footer(
            text=f"{len(events)} compétitions affichées (maximum 20)"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @ctf.command(
        name="info",
        description="Display details about a CTF competition",
    )
    @app_commands.describe(
        ctf_id="Competition ID",
    )
    async def info(
        self,
        interaction: discord.Interaction,
        ctf_id: app_commands.Range[int, 1, 2147483647],
    ):

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT
                    id, name, platform, url,
                    status, created_by, created_at,
                    starts_at, ends_at
                FROM ctf_events
                WHERE id = ?
                """,
                (ctf_id,),
            )

            event = await cursor.fetchone()

        if event is None:
            await interaction.response.send_message(
                message("not_found"),
                ephemeral=True,
            )
            return

        (
            event_id,
            name,
            platform,
            url,
            status,
            created_by,
            created_at,
            starts_at,
            ends_at,
        ) = event

        embed = discord.Embed(
            title=f"♛ CTF #{event_id} — {name}",
            color=discord.Color.dark_red(),
        )

        embed.add_field(
            name="Status",
            value=status_label(status),
            inline=True,
        )

        embed.add_field(
            name="Platform",
            value=platform or "Non renseignée",
            inline=True,
        )

        embed.add_field(
            name="Created by",
            value=f"<@{created_by}>",
            inline=True,
        )

        embed.add_field(
            name="Created at",
            value=created_at,
            inline=False,
        )

        if url:
            embed.add_field(
                name="Website",
                value=url,
                inline=False,
            )

        if starts_at:
            embed.add_field(
                name="Started at",
                value=starts_at,
                inline=True,
            )

        if ends_at:
            embed.add_field(
                name="Ended at",
                value=ends_at,
                inline=True,
            )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @ctf.command(
        name="start",
        description="Start a planned CTF competition",
    )
    @app_commands.describe(
        ctf_id="Competition ID",
    )
    async def start(
        self,
        interaction: discord.Interaction,
        ctf_id: app_commands.Range[int, 1, 2147483647],
    ):

        if not await self.check_manager(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT status
                FROM ctf_events
                WHERE id = ?
                """,
                (ctf_id,),
            )

            event = await cursor.fetchone()

            if event is None:
                await interaction.response.send_message(
                    message("not_found"),
                    ephemeral=True,
                )
                return

            if event[0] == "active":
                await interaction.response.send_message(
                    message("already_started"),
                    ephemeral=True,
                )
                return

            if event[0] != "planned":
                await interaction.response.send_message(
                    message("cannot_start"),
                    ephemeral=True,
                )
                return

            await database.execute(
                """
                UPDATE ctf_events
                SET status = 'active',
                    starts_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (ctf_id,),
            )

            await database.commit()

        await interaction.response.send_message(
            f"♛ **CTF #{ctf_id}** — {message('started')}",
            ephemeral=True,
        )

    @ctf.command(
        name="end",
        description="Finish an active CTF competition",
    )
    @app_commands.describe(
        ctf_id="Competition ID",
    )
    async def end(
        self,
        interaction: discord.Interaction,
        ctf_id: app_commands.Range[int, 1, 2147483647],
    ):

        if not await self.check_manager(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT status
                FROM ctf_events
                WHERE id = ?
                """,
                (ctf_id,),
            )

            event = await cursor.fetchone()

            if event is None:
                await interaction.response.send_message(
                    message("not_found"),
                    ephemeral=True,
                )
                return

            if event[0] == "finished":
                await interaction.response.send_message(
                    message("already_ended"),
                    ephemeral=True,
                )
                return

            if event[0] == "cancelled":
                await interaction.response.send_message(
                    "Cette compétition a été annulée.",
                    ephemeral=True,
                )
                return

            await database.execute(
                """
                UPDATE ctf_events
                SET status = 'finished',
                    ends_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (ctf_id,),
            )

            await database.commit()

        await interaction.response.send_message(
            f"♛ **CTF #{ctf_id}** — {message('ended')}",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(CTFCommands(bot))