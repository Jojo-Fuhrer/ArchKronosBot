
import aiosqlite
import discord

from discord import app_commands
from discord.ext import commands

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


TEXT = {
    "fr": {
        "server": "Cette commande doit être utilisée sur le serveur.",
        "register": "Inscris-toi d'abord avec `/team register`.",
        "added": "Entrée enregistrée avec succès !",
        "empty": "Aucune entrée trouvée.",
        "missing": "Entrée introuvable.",
        "title": "Le titre doit contenir entre 1 et 100 caractères.",
        "content": "Le contenu ne peut pas dépasser 3500 caractères.",
        "url": "URL invalide. Utilise http:// ou https://.",
        "saved": "Enregistré par",
    },
    "en": {
        "server": "This command must be used in a server.",
        "register": "Register first using `/team register`.",
        "added": "Entry saved successfully!",
        "empty": "No entries found.",
        "missing": "Entry not found.",
        "title": "Title must contain between 1 and 100 characters.",
        "content": "Content cannot exceed 3500 characters.",
        "url": "Invalid URL. Use http:// or https://.",
        "saved": "Saved by",
    },
}


def text(key):
    language = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in TEXT else "fr"
    return TEXT[language][key]


class KnowledgeCommands(commands.Cog):

    note = app_commands.Group(
        name="note",
        description="Manage technical notes",
    )

    writeup = app_commands.Group(
        name="writeup",
        description="Manage CTF writeups",
    )

    resource = app_commands.Group(
        name="resource",
        description="Manage technical resources",
    )

    def __init__(self, bot):
        self.bot = bot

    async def check_member(self, interaction):

        if interaction.guild is None:
            await interaction.response.send_message(
                text("server"),
                ephemeral=True,
            )
            return False

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                "SELECT discord_id FROM team_members WHERE discord_id = ?",
                (str(interaction.user.id),),
            )
            member = await cursor.fetchone()

        if member is None:
            await interaction.response.send_message(
                text("register"),
                ephemeral=True,
            )
            return False

        return True

    async def add_entry(
        self,
        interaction,
        entry_type,
        title,
        content,
        url="",
    ):

        if not await self.check_member(interaction):
            return

        title = title.strip()
        content = content.strip()
        url = url.strip()

        if not title or len(title) > 100:
            await interaction.response.send_message(
                text("title"),
                ephemeral=True,
            )
            return

        if len(content) > 3500:
            await interaction.response.send_message(
                text("content"),
                ephemeral=True,
            )
            return

        if url and not (
            url.startswith("https://")
            or url.startswith("http://")
        ):
            await interaction.response.send_message(
                text("url"),
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                INSERT INTO knowledge_entries (
                    entry_type,
                    title,
                    content,
                    url,
                    author_id
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    entry_type,
                    title,
                    content,
                    url,
                    str(interaction.user.id),
                ),
            )

            entry_id = cursor.lastrowid
            await database.commit()

        embed = discord.Embed(
            title=f"ARCHKRONOS - {entry_type.upper()} SAVED",
            description=f"**{title}**",
            color=discord.Color.dark_red(),
        )

        embed.add_field(
            name="Entry ID",
            value=f"`{entry_id}`",
            inline=True,
        )

        embed.add_field(
            name="Type",
            value=entry_type.title(),
            inline=True,
        )

        if url:
            embed.add_field(
                name="URL",
                value=url,
                inline=False,
            )

        embed.set_footer(
            text="ArchKronos | Four Minds. One Objective."
        )

        await interaction.response.send_message(
            content=text("added"),
            embed=embed,
            ephemeral=True,
        )

    async def list_entries(self, interaction, entry_type):

        if not await self.check_member(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT id, title, url, author_id, created_at
                FROM knowledge_entries
                WHERE entry_type = ?
                ORDER BY id DESC
                LIMIT 15
                """,
                (entry_type,),
            )

            entries = await cursor.fetchall()

        if not entries:
            await interaction.response.send_message(
                text("empty"),
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title=f"ARCHKRONOS - {entry_type.upper()} LIBRARY",
            color=discord.Color.dark_red(),
        )

        for entry_id, title, url, author_id, created_at in entries:

            value = (
                f"**ID:** `{entry_id}`\n"
                f"**Author:** <@{author_id}>\n"
                f"**Created:** {created_at}"
            )

            if url:
                value += f"\n**URL:** {url}"

            embed.add_field(
                name=title,
                value=value,
                inline=False,
            )

        embed.set_footer(
            text=f"{len(entries)} entries displayed (maximum 15)"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    async def view_entry(self, interaction, entry_type, entry_id):

        if not await self.check_member(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT title, content, url, author_id, created_at
                FROM knowledge_entries
                WHERE id = ? AND entry_type = ?
                """,
                (entry_id, entry_type),
            )

            entry = await cursor.fetchone()

        if entry is None:
            await interaction.response.send_message(
                text("missing"),
                ephemeral=True,
            )
            return

        title, content, url, author_id, created_at = entry

        embed = discord.Embed(
            title=f"#{entry_id} - {title}",
            description=content or "No content provided.",
            color=discord.Color.dark_red(),
        )

        if url:
            embed.add_field(
                name="URL",
                value=url,
                inline=False,
            )

        embed.add_field(
            name=text("saved"),
            value=f"<@{author_id}>",
            inline=True,
        )

        embed.add_field(
            name="Created at",
            value=created_at,
            inline=True,
        )

        embed.set_footer(
            text=f"ArchKronos | {entry_type.title()} Library"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ==============================================
    # NOTES
    # ==============================================

    @note.command(
        name="add",
        description="Add a technical note",
    )
    @app_commands.describe(
        title="Note title",
        content="Technical note content",
        url="Optional reference URL",
    )
    async def note_add(
        self,
        interaction: discord.Interaction,
        title: str,
        content: str,
        url: str = "",
    ):

        await self.add_entry(
            interaction,
            "note",
            title,
            content,
            url,
        )

    @note.command(
        name="list",
        description="List saved technical notes",
    )
    async def note_list(self, interaction: discord.Interaction):

        await self.list_entries(interaction, "note")

    @note.command(
        name="view",
        description="View a saved technical note",
    )
    @app_commands.describe(entry_id="Note ID")
    async def note_view(
        self,
        interaction: discord.Interaction,
        entry_id: app_commands.Range[int, 1, 2147483647],
    ):

        await self.view_entry(interaction, "note", entry_id)

    # ==============================================
    # WRITEUPS
    # ==============================================

    @writeup.command(
        name="add",
        description="Add a CTF writeup",
    )
    @app_commands.describe(
        title="Writeup title",
        content="Writeup content",
        url="Optional reference URL",
    )
    async def writeup_add(
        self,
        interaction: discord.Interaction,
        title: str,
        content: str,
        url: str = "",
    ):

        await self.add_entry(
            interaction,
            "writeup",
            title,
            content,
            url,
        )

    @writeup.command(
        name="list",
        description="List saved CTF writeups",
    )
    async def writeup_list(self, interaction: discord.Interaction):

        await self.list_entries(interaction, "writeup")

    @writeup.command(
        name="view",
        description="View a saved CTF writeup",
    )
    @app_commands.describe(entry_id="Writeup ID")
    async def writeup_view(
        self,
        interaction: discord.Interaction,
        entry_id: app_commands.Range[int, 1, 2147483647],
    ):

        await self.view_entry(interaction, "writeup", entry_id)

    # ==============================================
    # RESOURCES
    # ==============================================

    @resource.command(
        name="add",
        description="Add a technical resource",
    )
    @app_commands.describe(
        title="Resource title",
        url="Resource website",
        content="Optional resource description",
    )
    async def resource_add(
        self,
        interaction: discord.Interaction,
        title: str,
        url: str,
        content: str = "",
    ):

        await self.add_entry(
            interaction,
            "resource",
            title,
            content,
            url,
        )

    @resource.command(
        name="list",
        description="List saved technical resources",
    )
    async def resource_list(self, interaction: discord.Interaction):

        await self.list_entries(interaction, "resource")

    @resource.command(
        name="view",
        description="View a saved technical resource",
    )
    @app_commands.describe(entry_id="Resource ID")
    async def resource_view(
        self,
        interaction: discord.Interaction,
        entry_id: app_commands.Range[int, 1, 2147483647],
    ):

        await self.view_entry(interaction, "resource", entry_id)


async def setup(bot: commands.Bot):
    await bot.add_cog(KnowledgeCommands(bot))
