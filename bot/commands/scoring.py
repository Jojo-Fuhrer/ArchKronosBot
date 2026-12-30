
import aiosqlite
import discord

from discord import app_commands
from discord.ext import commands

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


MESSAGES = {
    "fr": {
        "server": "Cette commande doit être utilisée sur le serveur.",
        "profile": "Ce membre n'a pas encore de profil ArchKronos.",
        "score_title": "ARCHKRONOS - MEMBER SCORE",
        "leaderboard_title": "ARCHKRONOS - LEADERBOARD",
        "stats_title": "ARCHKRONOS - TEAM STATISTICS",
        "score": "Score",
        "solved": "Challenges résolus",
        "rank": "Classement",
        "members": "Membres enregistrés",
        "competitions": "Compétitions",
        "active": "Compétitions actives",
        "challenges": "Total des challenges",
        "total_solved": "Challenges résolus",
        "total_points": "Points cumulés",
        "empty": "Aucun membre enregistré.",
        "footer": "ArchKronos | Four Minds. One Objective.",
    },
    "en": {
        "server": "This command must be used in a server.",
        "profile": "This member does not have an ArchKronos profile yet.",
        "score_title": "ARCHKRONOS - MEMBER SCORE",
        "leaderboard_title": "ARCHKRONOS - LEADERBOARD",
        "stats_title": "ARCHKRONOS - TEAM STATISTICS",
        "score": "Score",
        "solved": "Challenges solved",
        "rank": "Team rank",
        "members": "Registered members",
        "competitions": "Competitions",
        "active": "Active competitions",
        "challenges": "Total challenges",
        "total_solved": "Challenges solved",
        "total_points": "Total points",
        "empty": "No registered members.",
        "footer": "ArchKronos | Four Minds. One Objective.",
    },
}


def text(key):
    language = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in MESSAGES else "fr"
    return MESSAGES[language][key]


class ScoringCommands(commands.Cog):

    def __init__(self, bot):
        self.bot = bot

    # ----------------------------------------------
    # MEMBER SCORE
    # ----------------------------------------------

    @app_commands.command(
        name="score",
        description="Display a team member's score",
    )
    @app_commands.describe(
        member="Member whose score you want to check",
    )
    async def score(
        self,
        interaction: discord.Interaction,
        member: discord.Member | None = None,
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                text("server"),
                ephemeral=True,
            )
            return

        target = member or interaction.user

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT
                    tm.display_name,
                    COALESCE(SUM(c.points), 0),
                    COUNT(DISTINCT c.id)
                FROM team_members tm
                LEFT JOIN flag_submissions fs
                    ON fs.discord_id = tm.discord_id
                    AND fs.is_correct = 1
                LEFT JOIN challenges c
                    ON c.id = fs.challenge_id
                WHERE tm.discord_id = ?
                GROUP BY tm.discord_id, tm.display_name
                """,
                (str(target.id),),
            )

            result = await cursor.fetchone()

            if result is None:
                await interaction.response.send_message(
                    text("profile"),
                    ephemeral=True,
                )
                return

            display_name, points, solved = result

            cursor = await database.execute(
                """
                SELECT COUNT(*)
                FROM team_members tm
                LEFT JOIN flag_submissions fs
                    ON fs.discord_id = tm.discord_id
                    AND fs.is_correct = 1
                LEFT JOIN challenges c
                    ON c.id = fs.challenge_id
                GROUP BY tm.discord_id
                HAVING tm.discord_id = ?
                """,
                (str(target.id),),
            )

            await cursor.fetchone()

            cursor = await database.execute(
                """
                SELECT discord_id, total_points
                FROM (
                    SELECT
                        tm.discord_id,
                        COALESCE(SUM(c.points), 0) AS total_points
                    FROM team_members tm
                    LEFT JOIN flag_submissions fs
                        ON fs.discord_id = tm.discord_id
                        AND fs.is_correct = 1
                    LEFT JOIN challenges c
                        ON c.id = fs.challenge_id
                    GROUP BY tm.discord_id
                )
                ORDER BY total_points DESC, discord_id ASC
                """
            )

            rankings = await cursor.fetchall()

        rank = next(
            (
                index
                for index, row in enumerate(rankings, start=1)
                if row[0] == str(target.id)
            ),
            0,
        )

        embed = discord.Embed(
            title=text("score_title"),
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
            name=text("score"),
            value=f"**{points}**",
            inline=True,
        )

        embed.add_field(
            name=text("solved"),
            value=str(solved),
            inline=True,
        )

        embed.add_field(
            name=text("rank"),
            value=f"#{rank}" if rank else "N/A",
            inline=True,
        )

        embed.set_footer(text=text("footer"))

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ----------------------------------------------
    # LEADERBOARD
    # ----------------------------------------------

    @app_commands.command(
        name="leaderboard",
        description="Display the ArchKronos team leaderboard",
    )
    async def leaderboard(
        self,
        interaction: discord.Interaction,
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                text("server"),
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT
                    tm.discord_id,
                    tm.display_name,
                    COALESCE(SUM(c.points), 0) AS total_points,
                    COUNT(DISTINCT c.id) AS solved_count
                FROM team_members tm
                LEFT JOIN flag_submissions fs
                    ON fs.discord_id = tm.discord_id
                    AND fs.is_correct = 1
                LEFT JOIN challenges c
                    ON c.id = fs.challenge_id
                GROUP BY tm.discord_id, tm.display_name
                ORDER BY
                    total_points DESC,
                    solved_count DESC,
                    tm.display_name COLLATE NOCASE ASC
                LIMIT 10
                """
            )

            members = await cursor.fetchall()

        if not members:
            await interaction.response.send_message(
                text("empty"),
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title=text("leaderboard_title"),
            color=discord.Color.dark_red(),
        )

        medals = ["🥇", "🥈", "🥉"]

        lines = []

        for index, member in enumerate(members, start=1):

            discord_id, display_name, points, solved = member

            medal = (
                medals[index - 1]
                if index <= 3
                else f"`#{index}`"
            )

            lines.append(
                f"{medal} **{display_name}**\n"
                f"└ <@{discord_id}> | "
                f"**{points} pts** | {solved} solved"
            )

        embed.description = "\n\n".join(lines)

        embed.set_footer(
            text=text("footer")
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ----------------------------------------------
    # TEAM STATISTICS
    # ----------------------------------------------

    @app_commands.command(
        name="stats",
        description="Display ArchKronos team statistics",
    )
    async def stats(
        self,
        interaction: discord.Interaction,
    ):

        if interaction.guild is None:
            await interaction.response.send_message(
                text("server"),
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                "SELECT COUNT(*) FROM team_members"
            )
            members = (await cursor.fetchone())[0]

            cursor = await database.execute(
                "SELECT COUNT(*), "
                "SUM(CASE WHEN status = 'active' THEN 1 ELSE 0 END) "
                "FROM ctf_events"
            )
            competitions, active = await cursor.fetchone()

            cursor = await database.execute(
                """
                SELECT
                    COUNT(*),
                    SUM(CASE WHEN status = 'solved' THEN 1 ELSE 0 END)
                FROM challenges
                """
            )
            challenges, solved = await cursor.fetchone()

            cursor = await database.execute(
                """
                SELECT COALESCE(SUM(c.points), 0)
                FROM flag_submissions fs
                JOIN challenges c
                    ON c.id = fs.challenge_id
                WHERE fs.is_correct = 1
                """
            )
            total_points = (await cursor.fetchone())[0]

        embed = discord.Embed(
            title=text("stats_title"),
            color=discord.Color.dark_red(),
        )

        embed.add_field(
            name=text("members"),
            value=str(members),
            inline=True,
        )

        embed.add_field(
            name=text("competitions"),
            value=str(competitions),
            inline=True,
        )

        embed.add_field(
            name=text("active"),
            value=str(active or 0),
            inline=True,
        )

        embed.add_field(
            name=text("challenges"),
            value=str(challenges),
            inline=True,
        )

        embed.add_field(
            name=text("total_solved"),
            value=str(solved or 0),
            inline=True,
        )

        embed.add_field(
            name=text("total_points"),
            value=f"**{total_points}**",
            inline=True,
        )

        embed.set_footer(text=text("footer"))

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(ScoringCommands(bot))
