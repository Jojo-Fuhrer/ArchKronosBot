import discord
import aiosqlite

from discord import app_commands
from discord.ext import commands

from bot.database.connection import DATABASE_PATH


ROLE_LABELS = {
    "founder": "Founder",
    "leader": "Team Leader",
    "operator": "Operator",
    "specialist": "Specialist",
}

SPECIALTY_LABELS = {
    "web": "Web",
    "crypto": "Cryptography",
    "pwn": "Pwn",
    "reverse": "Reverse Engineering",
    "forensics": "Forensics",
    "osint": "OSINT",
    "misc": "Miscellaneous",
    "general": "General",
}


class TeamCommands(commands.Cog):

    team = app_commands.Group(
        name="team",
        description="ArchKronos team management",
    )

    def __init__(self, bot):
        self.bot = bot

    @team.command(
        name="register",
        description="Register your ArchKronos profile",
    )
    @app_commands.choices(
        specialty=[
            app_commands.Choice(name="Web", value="web"),
            app_commands.Choice(name="Crypto", value="crypto"),
            app_commands.Choice(name="Pwn", value="pwn"),
            app_commands.Choice(name="Reverse", value="reverse"),
            app_commands.Choice(name="Forensics", value="forensics"),
            app_commands.Choice(name="OSINT", value="osint"),
            app_commands.Choice(name="Misc", value="misc"),
            app_commands.Choice(name="General", value="general"),
        ]
    )
    async def register(
        self,
        interaction: discord.Interaction,
        specialty: app_commands.Choice[str],
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                "Cette commande doit etre utilisee sur le serveur.",
                ephemeral=True,
            )
            return

        user = interaction.user

        async with aiosqlite.connect(DATABASE_PATH) as database:

            await database.execute(
                """
                INSERT INTO team_members (
                    discord_id,
                    display_name,
                    specialty
                )
                VALUES (?, ?, ?)

                ON CONFLICT(discord_id)
                DO UPDATE SET
                    display_name = excluded.display_name,
                    specialty = excluded.specialty,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (
                    str(user.id),
                    user.display_name,
                    specialty.value,
                ),
            )

            await database.commit()

        embed = discord.Embed(
            title="ARCHKRONOS - PROFILE REGISTERED",
            description=(
                f"Bienvenue dans l'equipe, {user.mention} !"
            ),
            color=discord.Color.dark_red(),
        )

        embed.add_field(
            name="Member",
            value=user.display_name,
            inline=True,
        )

        embed.add_field(
            name="Role",
            value="Specialist (par defaut)",
            inline=True,
        )

        embed.add_field(
            name="Specialty",
            value=SPECIALTY_LABELS[specialty.value],
            inline=True,
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @team.command(
        name="profile",
        description="Display a team member profile",
    )
    @app_commands.describe(
        member="Member whose profile you want to view",
    )
    async def profile(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
    ):

        target = member or interaction.user

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT display_name, role, specialty
                FROM team_members
                WHERE discord_id = ?
                """,
                (str(target.id),),
            )

            row = await cursor.fetchone()

        if row is None:

            await interaction.response.send_message(
                f"{target.display_name} n'a pas encore de profil. "
                "Utilise `/team register` pour t'enregistrer.",
                ephemeral=True,
            )
            return

        display_name, role, specialty = row

        embed = discord.Embed(
            title="ARCHKRONOS - MEMBER PROFILE",
            color=discord.Color.dark_red(),
        )

        embed.set_thumbnail(
            url=target.display_avatar.url,
        )

        embed.add_field(
            name="Member",
            value=f"{target.mention}\n{display_name}",
            inline=False,
        )

        embed.add_field(
            name="Role",
            value=ROLE_LABELS.get(role, role),
            inline=True,
        )

        embed.add_field(
            name="Specialty",
            value=SPECIALTY_LABELS.get(specialty, specialty),
            inline=True,
        )

        embed.set_footer(
            text="ArchKronos | Four Minds. One Objective."
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @team.command(
        name="list",
        description="Display all registered team members",
    )
    async def list_members(
        self,
        interaction: discord.Interaction,
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                "Cette commande doit etre utilisee sur le serveur.",
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT discord_id, display_name, role, specialty
                FROM team_members
                ORDER BY
                    CASE role
                        WHEN 'founder' THEN 1
                        WHEN 'leader' THEN 2
                        WHEN 'operator' THEN 3
                        ELSE 4
                    END,
                    display_name
                """
            )

            members = await cursor.fetchall()

        if not members:

            await interaction.response.send_message(
                "Aucun membre n'est encore enregistre.",
                ephemeral=True,
            )
            return

        lines = []

        for discord_id, display_name, role, specialty in members:

            discord_member = interaction.guild.get_member(
                int(discord_id)
            )

            mention = (
                discord_member.mention
                if discord_member
                else display_name
            )

            role_name = ROLE_LABELS.get(role, role)

            specialty_name = SPECIALTY_LABELS.get(
                specialty,
                specialty,
            )

            lines.append(
                f"**{mention}**\n"
                f"└ {role_name} | {specialty_name}"
            )

        embed = discord.Embed(
            title="ARCHKRONOS - TEAM ROSTER",
            description="\n\n".join(lines),
            color=discord.Color.dark_red(),
        )

        embed.set_footer(
            text=f"Registered members: {len(members)}"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    @team.command(
        name="setrole",
        description="Assign a role to a registered team member",
    )
    @app_commands.describe(
        member="Member whose role you want to change",
        role="New team role",
    )
    @app_commands.choices(
        role=[
            app_commands.Choice(name="Founder", value="founder"),
            app_commands.Choice(name="Team Leader", value="leader"),
            app_commands.Choice(name="Operator", value="operator"),
            app_commands.Choice(name="Specialist", value="specialist"),
        ]
    )
    async def set_role(
        self,
        interaction: discord.Interaction,
        member: discord.Member,
        role: app_commands.Choice[str],
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                "Cette commande doit etre utilisee sur le serveur.",
                ephemeral=True,
            )
            return

        if interaction.user.id != interaction.guild.owner_id:
            await interaction.response.send_message(
                "Seul le proprietaire du serveur peut attribuer "
                "les roles de l'equipe.",
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT discord_id
                FROM team_members
                WHERE role = 'founder'
                LIMIT 1
                """
            )

            existing_founder = await cursor.fetchone()

            if (
                role.value == "founder"
                and existing_founder is not None
                and existing_founder[0] != str(member.id)
            ):
                await interaction.response.send_message(
                    "Un Founder existe deja. "
                    "Reattribue d'abord son role avant d'en nommer un autre.",
                    ephemeral=True,
                )
                return

            cursor = await database.execute(
                """
                UPDATE team_members
                SET role = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE discord_id = ?
                """,
                (
                    role.value,
                    str(member.id),
                ),
            )

            if cursor.rowcount == 0:
                await interaction.response.send_message(
                    "Ce membre n'a pas encore de profil. "
                    "Il doit utiliser `/team register` d'abord.",
                    ephemeral=True,
                )
                return

            await database.commit()

        await interaction.response.send_message(
            f"Le role de {member.mention} est maintenant "
            f"**{ROLE_LABELS[role.value]}**.",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(TeamCommands(bot))