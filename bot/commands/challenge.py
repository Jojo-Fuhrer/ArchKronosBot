
import discord
import aiosqlite

from discord import app_commands
from discord.ext import commands

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


MANAGEMENT_ROLES = {"founder", "leader"}

CATEGORIES = {
    "web": "Web",
    "crypto": "Cryptography",
    "pwn": "Pwn",
    "reverse": "Reverse Engineering",
    "forensics": "Forensics",
    "osint": "OSINT",
    "misc": "Miscellaneous",
}

DIFFICULTIES = {
    "easy": "Easy",
    "medium": "Medium",
    "hard": "Hard",
    "expert": "Expert",
}

STATUSES = {
    "open": "Open",
    "claimed": "Claimed",
    "solved": "Solved",
    "closed": "Closed",
}

TEXT = {
    "fr": {
        "server": "Cette commande doit être utilisée sur le serveur.",
        "register": "Inscris-toi d'abord avec `/team register`.",
        "manager": "Cette action est réservée aux Founder et Team Leader.",
        "ctf_missing": "Compétition introuvable.",
        "ctf_unavailable": "Cette compétition est terminée ou annulée.",
        "challenge_missing": "Challenge introuvable.",
        "created": "Challenge créé avec succès !",
        "empty": "Aucun challenge trouvé.",
        "not_open": "Ce challenge n'est pas disponible.",
        "claimed": "Challenge pris en charge !",
        "already_claimed": "Ce challenge est déjà attribué.",
        "not_assigned": "Ce challenge ne t'est pas attribué.",
        "released": "Challenge libéré avec succès !",
        "assigned": "Challenge attribué avec succès !",
        "solved_locked": "Un challenge résolu ne peut pas être modifié ici.",
        "inactive_ctf": "La compétition doit être active pour prendre ce challenge.",
        "target_missing": "Ce membre doit d'abord utiliser `/team register`.",
        "updated": "Statut du challenge mis à jour !",
    },
    "en": {
        "server": "This command must be used in a server.",
        "register": "Register first using `/team register`.",
        "manager": "This action is restricted to Founders and Team Leaders.",
        "ctf_missing": "Competition not found.",
        "ctf_unavailable": "This competition is finished or cancelled.",
        "challenge_missing": "Challenge not found.",
        "created": "Challenge created successfully!",
        "empty": "No challenges found.",
        "not_open": "This challenge is not available.",
        "claimed": "Challenge claimed successfully!",
        "already_claimed": "This challenge is already assigned.",
        "not_assigned": "This challenge is not assigned to you.",
        "released": "Challenge released successfully!",
        "assigned": "Challenge assigned successfully!",
        "solved_locked": "A solved challenge cannot be modified here.",
        "inactive_ctf": "The competition must be active to claim this challenge.",
        "target_missing": "This member must register using `/team register` first.",
        "updated": "Challenge status updated!",
    },
}


def msg(key):
    language = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in TEXT else "fr"
    return TEXT[language][key]


class ChallengeCommands(commands.Cog):

    challenge = app_commands.Group(
        name="challenge",
        description="Manage CTF challenges",
    )

    def __init__(self, bot):
        self.bot = bot

    async def get_role(self, user_id):
        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                "SELECT role FROM team_members WHERE discord_id = ?",
                (str(user_id),),
            )
            row = await cursor.fetchone()

        return row[0] if row else None

    async def check_registered(self, interaction):
        if interaction.guild is None:
            await interaction.response.send_message(
                msg("server"), ephemeral=True
            )
            return False

        role = await self.get_role(interaction.user.id)

        if role is None:
            await interaction.response.send_message(
                msg("register"), ephemeral=True
            )
            return False

        return True

    async def check_manager(self, interaction):
        if not await self.check_registered(interaction):
            return False

        role = await self.get_role(interaction.user.id)

        if role not in MANAGEMENT_ROLES:
            await interaction.response.send_message(
                msg("manager"), ephemeral=True
            )
            return False

        return True

    # ADD

    @challenge.command(
        name="add",
        description="Create a new CTF challenge",
    )
    @app_commands.describe(
        ctf_id="Competition ID",
        title="Challenge title",
        category="Challenge category",
        difficulty="Challenge difficulty",
        points="Challenge points",
        description="Challenge description",
    )
    @app_commands.choices(
        category=[
            app_commands.Choice(name="Web", value="web"),
            app_commands.Choice(name="Crypto", value="crypto"),
            app_commands.Choice(name="Pwn", value="pwn"),
            app_commands.Choice(name="Reverse", value="reverse"),
            app_commands.Choice(name="Forensics", value="forensics"),
            app_commands.Choice(name="OSINT", value="osint"),
            app_commands.Choice(name="Misc", value="misc"),
        ],
        difficulty=[
            app_commands.Choice(name="Easy", value="easy"),
            app_commands.Choice(name="Medium", value="medium"),
            app_commands.Choice(name="Hard", value="hard"),
            app_commands.Choice(name="Expert", value="expert"),
        ],
    )
    async def add(
        self,
        interaction: discord.Interaction,
        ctf_id: app_commands.Range[int, 1, 2147483647],
        title: str,
        category: app_commands.Choice[str],
        difficulty: app_commands.Choice[str],
        points: app_commands.Range[int, 0, 100000],
        description: str = "",
    ):
        if not await self.check_manager(interaction):
            return

        title = title.strip()
        description = description.strip()

        if not title or len(title) > 100:
            await interaction.response.send_message(
                "Title must contain between 1 and 100 characters.",
                ephemeral=True,
            )
            return

        if len(description) > 1000:
            await interaction.response.send_message(
                "Description cannot exceed 1000 characters.",
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                "SELECT status FROM ctf_events WHERE id = ?",
                (ctf_id,),
            )
            event = await cursor.fetchone()

            if event is None:
                await interaction.response.send_message(
                    msg("ctf_missing"), ephemeral=True
                )
                return

            if event[0] in ("finished", "cancelled"):
                await interaction.response.send_message(
                    msg("ctf_unavailable"), ephemeral=True
                )
                return

            cursor = await database.execute(
                """
                INSERT INTO challenges (
                    ctf_id, title, category, difficulty,
                    points, description, created_by
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    ctf_id,
                    title,
                    category.value,
                    difficulty.value,
                    points,
                    description,
                    str(interaction.user.id),
                ),
            )

            challenge_id = cursor.lastrowid
            await database.commit()

        embed = discord.Embed(
            title="ARCHKRONOS - CHALLENGE CREATED",
            description=f"**{title}**",
            color=discord.Color.dark_red(),
        )

        embed.add_field(name="Challenge ID", value=f"`{challenge_id}`")
        embed.add_field(name="Competition ID", value=f"`{ctf_id}`")
        embed.add_field(name="Category", value=CATEGORIES[category.value])
        embed.add_field(name="Difficulty", value=DIFFICULTIES[difficulty.value])
        embed.add_field(name="Points", value=str(points))
        embed.add_field(name="Status", value="Open")

        if description:
            embed.add_field(
                name="Description",
                value=description,
                inline=False,
            )

        embed.set_footer(
            text="ArchKronos | Four Minds. One Objective."
        )

        await interaction.response.send_message(
            content=msg("created"),
            embed=embed,
            ephemeral=True,
        )

    # LIST

    @challenge.command(
        name="list",
        description="List challenges from a competition",
    )
    @app_commands.describe(
        ctf_id="Competition ID",
        status="Filter challenges by status",
    )
    @app_commands.choices(
        status=[
            app_commands.Choice(name="All", value="all"),
            app_commands.Choice(name="Open", value="open"),
            app_commands.Choice(name="Claimed", value="claimed"),
            app_commands.Choice(name="Solved", value="solved"),
            app_commands.Choice(name="Closed", value="closed"),
        ],
    )
    async def list_challenges(
        self,
        interaction: discord.Interaction,
        ctf_id: app_commands.Range[int, 1, 2147483647],
        status: app_commands.Choice[str] | None = None,
    ):
        selected_status = status.value if status else "all"

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                "SELECT name FROM ctf_events WHERE id = ?",
                (ctf_id,),
            )
            event = await cursor.fetchone()

            if event is None:
                await interaction.response.send_message(
                    msg("ctf_missing"), ephemeral=True
                )
                return

            if selected_status == "all":
                cursor = await database.execute(
                    """
                    SELECT id, title, category, difficulty,
                           points, status, assigned_to
                    FROM challenges
                    WHERE ctf_id = ?
                    ORDER BY id DESC
                    LIMIT 20
                    """,
                    (ctf_id,),
                )
            else:
                cursor = await database.execute(
                    """
                    SELECT id, title, category, difficulty,
                           points, status, assigned_to
                    FROM challenges
                    WHERE ctf_id = ? AND status = ?
                    ORDER BY id DESC
                    LIMIT 20
                    """,
                    (ctf_id, selected_status),
                )

            challenges = await cursor.fetchall()

        if not challenges:
            await interaction.response.send_message(
                msg("empty"), ephemeral=True
            )
            return

        embed = discord.Embed(
            title=f"ARCHKRONOS - CHALLENGES | CTF #{ctf_id}",
            description=f"Competition: **{event[0]}**",
            color=discord.Color.dark_red(),
        )

        for item in challenges:
            cid, title, category, difficulty, points, status, assigned_to = item

            assignee = f"<@{assigned_to}>" if assigned_to else "Unassigned"

            embed.add_field(
                name=f"#{cid} - {title}",
                value=(
                    f"**Category:** {CATEGORIES[category]}\n"
                    f"**Difficulty:** {DIFFICULTIES[difficulty]}\n"
                    f"**Points:** {points}\n"
                    f"**Status:** {STATUSES[status]}\n"
                    f"**Assigned to:** {assignee}"
                ),
                inline=False,
            )

        embed.set_footer(
            text=f"{len(challenges)} challenges displayed (maximum 20)"
        )

        await interaction.response.send_message(
            embed=embed, ephemeral=True
        )

    # INFO

    @challenge.command(
        name="info",
        description="Display challenge details",
    )
    @app_commands.describe(challenge_id="Challenge ID")
    async def info(
        self,
        interaction: discord.Interaction,
        challenge_id: app_commands.Range[int, 1, 2147483647],
    ):
        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT c.id, c.ctf_id, c.title, c.category,
                       c.difficulty, c.points, c.description,
                       c.status, c.assigned_to, c.created_by,
                       c.created_at, e.name
                FROM challenges c
                JOIN ctf_events e ON e.id = c.ctf_id
                WHERE c.id = ?
                """,
                (challenge_id,),
            )
            row = await cursor.fetchone()

        if row is None:
            await interaction.response.send_message(
                msg("challenge_missing"), ephemeral=True
            )
            return

        (
            cid, ctf_id, title, category, difficulty, points,
            description, status, assigned_to, created_by,
            created_at, ctf_name,
        ) = row

        embed = discord.Embed(
            title=f"CHALLENGE #{cid} - {title}",
            description=description or "No description provided.",
            color=discord.Color.dark_red(),
        )

        embed.add_field(
            name="Competition",
            value=f"#{ctf_id} - {ctf_name}",
            inline=False,
        )
        embed.add_field(name="Category", value=CATEGORIES[category])
        embed.add_field(name="Difficulty", value=DIFFICULTIES[difficulty])
        embed.add_field(name="Points", value=str(points))
        embed.add_field(name="Status", value=STATUSES[status])
        embed.add_field(
            name="Assigned to",
            value=f"<@{assigned_to}>" if assigned_to else "Unassigned",
        )
        embed.add_field(name="Created by", value=f"<@{created_by}>")
        embed.add_field(name="Created at", value=created_at, inline=False)

        await interaction.response.send_message(
            embed=embed, ephemeral=True
        )

    # CLAIM

    @challenge.command(
        name="claim",
        description="Claim an available challenge",
    )
    @app_commands.describe(challenge_id="Challenge ID")
    async def claim(
        self,
        interaction: discord.Interaction,
        challenge_id: app_commands.Range[int, 1, 2147483647],
    ):
        if not await self.check_registered(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT c.status, e.status
                FROM challenges c
                JOIN ctf_events e ON e.id = c.ctf_id
                WHERE c.id = ?
                """,
                (challenge_id,),
            )
            row = await cursor.fetchone()

            if row is None:
                await interaction.response.send_message(
                    msg("challenge_missing"), ephemeral=True
                )
                return

            challenge_status, ctf_status = row

            if challenge_status != "open":
                await interaction.response.send_message(
                    msg("not_open"), ephemeral=True
                )
                return

            if ctf_status != "active":
                await interaction.response.send_message(
                    msg("inactive_ctf"), ephemeral=True
                )
                return

            cursor = await database.execute(
                """
                UPDATE challenges
                SET status = 'claimed',
                    assigned_to = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ? AND status = 'open'
                """,
                (str(interaction.user.id), challenge_id),
            )

            if cursor.rowcount == 0:
                await interaction.response.send_message(
                    msg("already_claimed"), ephemeral=True
                )
                return

            await database.commit()

        await interaction.response.send_message(
            f"Challenge #{challenge_id}: {msg('claimed')}",
            ephemeral=True,
        )

    # ASSIGN

    @challenge.command(
        name="assign",
        description="Assign a challenge to a team member",
    )
    @app_commands.describe(
        challenge_id="Challenge ID",
        member="Registered team member",
    )
    async def assign(
        self,
        interaction: discord.Interaction,
        challenge_id: app_commands.Range[int, 1, 2147483647],
        member: discord.Member,
    ):
        if not await self.check_manager(interaction):
            return

        if await self.get_role(member.id) is None:
            await interaction.response.send_message(
                msg("target_missing"), ephemeral=True
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT c.status, e.status
                FROM challenges c
                JOIN ctf_events e ON e.id = c.ctf_id
                WHERE c.id = ?
                """,
                (challenge_id,),
            )
            row = await cursor.fetchone()

            if row is None:
                await interaction.response.send_message(
                    msg("challenge_missing"), ephemeral=True
                )
                return

            challenge_status, ctf_status = row

            if challenge_status in ("solved", "closed"):
                await interaction.response.send_message(
                    msg("not_open"), ephemeral=True
                )
                return

            if ctf_status in ("finished", "cancelled"):
                await interaction.response.send_message(
                    msg("ctf_unavailable"), ephemeral=True
                )
                return

            await database.execute(
                """
                UPDATE challenges
                SET status = 'claimed',
                    assigned_to = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (str(member.id), challenge_id),
            )
            await database.commit()

        await interaction.response.send_message(
            f"Challenge #{challenge_id} assigned to {member.mention}.\n"
            f"{msg('assigned')}",
            ephemeral=True,
        )

    # RELEASE

    @challenge.command(
        name="release",
        description="Release an assigned challenge",
    )
    @app_commands.describe(challenge_id="Challenge ID")
    async def release(
        self,
        interaction: discord.Interaction,
        challenge_id: app_commands.Range[int, 1, 2147483647],
    ):
        if not await self.check_registered(interaction):
            return

        role = await self.get_role(interaction.user.id)

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT status, assigned_to
                FROM challenges
                WHERE id = ?
                """,
                (challenge_id,),
            )
            row = await cursor.fetchone()

            if row is None:
                await interaction.response.send_message(
                    msg("challenge_missing"), ephemeral=True
                )
                return

            status, assigned_to = row

            if status != "claimed":
                await interaction.response.send_message(
                    msg("not_open"), ephemeral=True
                )
                return

            is_manager = role in MANAGEMENT_ROLES
            is_assignee = assigned_to == str(interaction.user.id)

            if not is_manager and not is_assignee:
                await interaction.response.send_message(
                    msg("not_assigned"), ephemeral=True
                )
                return

            await database.execute(
                """
                UPDATE challenges
                SET status = 'open',
                    assigned_to = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (challenge_id,),
            )
            await database.commit()

        await interaction.response.send_message(
            f"Challenge #{challenge_id}: {msg('released')}",
            ephemeral=True,
        )

    # UPDATE

    @challenge.command(
        name="update",
        description="Change a challenge status",
    )
    @app_commands.describe(
        challenge_id="Challenge ID",
        status="New challenge status",
    )
    @app_commands.choices(
        status=[
            app_commands.Choice(name="Open", value="open"),
            app_commands.Choice(name="Closed", value="closed"),
        ],
    )
    async def update(
        self,
        interaction: discord.Interaction,
        challenge_id: app_commands.Range[int, 1, 2147483647],
        status: app_commands.Choice[str],
    ):
        if not await self.check_manager(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                "SELECT status FROM challenges WHERE id = ?",
                (challenge_id,),
            )
            row = await cursor.fetchone()

            if row is None:
                await interaction.response.send_message(
                    msg("challenge_missing"), ephemeral=True
                )
                return

            if row[0] == "solved":
                await interaction.response.send_message(
                    msg("solved_locked"), ephemeral=True
                )
                return

            await database.execute(
                """
                UPDATE challenges
                SET status = ?,
                    assigned_to = NULL,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (status.value, challenge_id),
            )
            await database.commit()

        await interaction.response.send_message(
            f"Challenge #{challenge_id}: {msg('updated')}\n"
            f"New status: **{STATUSES[status.value]}**",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(ChallengeCommands(bot))
