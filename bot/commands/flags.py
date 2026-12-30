import hashlib
import hmac

import aiosqlite
import discord

from discord import app_commands
from discord.ext import commands

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


MANAGEMENT_ROLES = {"founder", "leader"}

MESSAGES = {
    "fr": {
        "server": "Cette commande doit être utilisée sur le serveur.",
        "register": "Inscris-toi d'abord avec `/team register`.",
        "manager": "Cette commande est réservée aux Founder et Team Leader.",
        "not_found": "Challenge introuvable.",
        "unavailable": "Ce challenge ne peut plus recevoir de flag.",
        "configured": "Le flag attendu a été configuré avec succès.",
        "required": "Aucun flag attendu n'a été configuré.",
        "not_claimed": "Tu dois d'abord prendre en charge ce challenge.",
        "not_assigned": "Ce challenge ne t'est pas attribué.",
        "inactive": "La compétition doit être active pour soumettre un flag.",
        "invalid": "Flag incorrect. Réessaie.",
        "correct": "Flag correct ! Challenge résolu.",
        "already_solved": "Ce challenge est déjà résolu.",
        "rate_limit": "Trop de tentatives. Réessaie dans quelques minutes.",
        "length": "Le flag doit contenir entre 1 et 256 caractères.",
        "points": "Points obtenus",
    },
    "en": {
        "server": "This command must be used in a server.",
        "register": "Register first using `/team register`.",
        "manager": "This command is restricted to Founders and Team Leaders.",
        "not_found": "Challenge not found.",
        "unavailable": "This challenge cannot accept flags anymore.",
        "configured": "Expected flag configured successfully.",
        "required": "No expected flag has been configured.",
        "not_claimed": "You must claim this challenge first.",
        "not_assigned": "This challenge is not assigned to you.",
        "inactive": "The competition must be active to submit a flag.",
        "invalid": "Incorrect flag. Try again.",
        "correct": "Correct flag! Challenge solved.",
        "already_solved": "This challenge has already been solved.",
        "rate_limit": "Too many attempts. Try again in a few minutes.",
        "length": "The flag must contain between 1 and 256 characters.",
        "points": "Points earned",
    },
}


def msg(key):
    language = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in MESSAGES else "fr"
    return MESSAGES[language][key]


def hash_flag(flag_value: str) -> str:
    return hashlib.sha256(
        flag_value.encode("utf-8")
    ).hexdigest()


class FlagCommands(commands.Cog):

    flag = app_commands.Group(
        name="flag",
        description="Configure and submit CTF flags",
    )

    def __init__(self, bot):
        self.bot = bot

    async def get_role(self, user_id):

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT role
                FROM team_members
                WHERE discord_id = ?
                """,
                (str(user_id),),
            )
            row = await cursor.fetchone()

        return row[0] if row else None

    async def check_registered(self, interaction):

        if interaction.guild is None:
            await interaction.response.send_message(
                msg("server"),
                ephemeral=True,
            )
            return False

        role = await self.get_role(interaction.user.id)

        if role is None:
            await interaction.response.send_message(
                msg("register"),
                ephemeral=True,
            )
            return False

        return True

    async def check_manager(self, interaction):

        if not await self.check_registered(interaction):
            return False

        role = await self.get_role(interaction.user.id)

        if role not in MANAGEMENT_ROLES:
            await interaction.response.send_message(
                msg("manager"),
                ephemeral=True,
            )
            return False

        return True

    # --------------------------------------------------
    # CONFIGURE EXPECTED FLAG
    # --------------------------------------------------

    @flag.command(
        name="set",
        description="Configure the expected flag for a challenge",
    )
    @app_commands.describe(
        challenge_id="Challenge ID",
        flag_value="Expected flag (keep this command private)",
    )
    async def set_flag(
        self,
        interaction: discord.Interaction,
        challenge_id: app_commands.Range[int, 1, 2147483647],
        flag_value: str,
    ):

        if not await self.check_manager(interaction):
            return

        flag_value = flag_value.strip()

        if not flag_value or len(flag_value) > 256:
            await interaction.response.send_message(
                msg("length"),
                ephemeral=True,
            )
            return

        expected_hash = hash_flag(flag_value)

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT status
                FROM challenges
                WHERE id = ?
                """,
                (challenge_id,),
            )

            challenge = await cursor.fetchone()

            if challenge is None:
                await interaction.response.send_message(
                    msg("not_found"),
                    ephemeral=True,
                )
                return

            if challenge[0] in ("solved", "closed"):
                await interaction.response.send_message(
                    msg("unavailable"),
                    ephemeral=True,
                )
                return

            await database.execute(
                """
                UPDATE challenges
                SET expected_flag_hash = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (expected_hash, challenge_id),
            )

            await database.commit()

        await interaction.response.send_message(
            f"Challenge #{challenge_id}: {msg('configured')}\n"
            "The flag is stored as a SHA-256 hash.",
            ephemeral=True,
        )

    # --------------------------------------------------
    # SUBMIT FLAG
    # --------------------------------------------------

    @flag.command(
        name="submit",
        description="Submit a flag for an assigned challenge",
    )
    @app_commands.describe(
        challenge_id="Challenge ID",
        flag_value="Your flag submission",
    )
    async def submit(
        self,
        interaction: discord.Interaction,
        challenge_id: app_commands.Range[int, 1, 2147483647],
        flag_value: str,
    ):

        if not await self.check_registered(interaction):
            return

        flag_value = flag_value.strip()

        if not flag_value or len(flag_value) > 256:
            await interaction.response.send_message(
                msg("length"),
                ephemeral=True,
            )
            return

        submitted_hash = hash_flag(flag_value)

        result_message = None
        earned_points = 0

        async with aiosqlite.connect(DATABASE_PATH) as database:

            await database.execute("BEGIN IMMEDIATE")

            cursor = await database.execute(
                """
                SELECT
                    c.status,
                    c.assigned_to,
                    c.expected_flag_hash,
                    c.points,
                    e.status
                FROM challenges c
                JOIN ctf_events e ON e.id = c.ctf_id
                WHERE c.id = ?
                """,
                (challenge_id,),
            )

            challenge = await cursor.fetchone()

            if challenge is None:
                await database.rollback()
                result_message = msg("not_found")

            else:
                (
                    challenge_status,
                    assigned_to,
                    expected_hash,
                    points,
                    ctf_status,
                ) = challenge

                if challenge_status == "solved":
                    await database.rollback()
                    result_message = msg("already_solved")

                elif challenge_status in ("open", "closed"):
                    await database.rollback()
                    result_message = msg("not_claimed")

                elif assigned_to != str(interaction.user.id):
                    await database.rollback()
                    result_message = msg("not_assigned")

                elif ctf_status != "active":
                    await database.rollback()
                    result_message = msg("inactive")

                elif not expected_hash:
                    await database.rollback()
                    result_message = msg("required")

                else:
                    cursor = await database.execute(
                        """
                        SELECT COUNT(*)
                        FROM flag_submissions
                        WHERE challenge_id = ?
                          AND discord_id = ?
                          AND is_correct = 0
                          AND submitted_at >= datetime('now', '-5 minutes')
                        """,
                        (
                            challenge_id,
                            str(interaction.user.id),
                        ),
                    )

                    attempt_row = await cursor.fetchone()
                    attempts = attempt_row[0]

                    if attempts >= 5:
                        await database.rollback()
                        result_message = msg("rate_limit")

                    else:

                        is_correct = hmac.compare_digest(
                            submitted_hash,
                            expected_hash,
                        )

                        if is_correct:

                            cursor = await database.execute(
                                """
                                UPDATE challenges
                                SET status = 'solved',
                                    updated_at = CURRENT_TIMESTAMP
                                WHERE id = ?
                                  AND status = 'claimed'
                                  AND assigned_to = ?
                                """,
                                (
                                    challenge_id,
                                    str(interaction.user.id),
                                ),
                            )

                            if cursor.rowcount == 0:
                                await database.rollback()
                                result_message = msg("already_solved")

                            else:
                                await database.execute(
                                    """
                                    INSERT INTO flag_submissions (
                                        challenge_id,
                                        discord_id,
                                        flag_hash,
                                        is_correct
                                    )
                                    VALUES (?, ?, ?, 1)

                                    ON CONFLICT (
                                        challenge_id,
                                        discord_id,
                                        flag_hash
                                    )
                                    DO UPDATE SET
                                        is_correct = 1,
                                        submitted_at = CURRENT_TIMESTAMP
                                    """,
                                    (
                                        challenge_id,
                                        str(interaction.user.id),
                                        submitted_hash,
                                    ),
                                )

                                await database.commit()

                                earned_points = points
                                result_message = msg("correct")

                        else:
                            await database.execute(
                                """
                                INSERT OR IGNORE INTO flag_submissions (
                                    challenge_id,
                                    discord_id,
                                    flag_hash,
                                    is_correct
                                )
                                VALUES (?, ?, ?, 0)
                                """,
                                (
                                    challenge_id,
                                    str(interaction.user.id),
                                    submitted_hash,
                                ),
                            )

                            await database.commit()

                            result_message = msg("invalid")

        if earned_points:
            embed = discord.Embed(
                title="ARCHKRONOS - CHALLENGE SOLVED",
                description=result_message,
                color=discord.Color.dark_green(),
            )

            embed.add_field(
                name="Challenge",
                value=f"#{challenge_id}",
                inline=True,
            )

            embed.add_field(
                name=msg("points"),
                value=f"+{earned_points}",
                inline=True,
            )

            await interaction.response.send_message(
                embed=embed,
                ephemeral=True,
            )

        else:
            await interaction.response.send_message(
                result_message,
                ephemeral=True,
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(FlagCommands(bot))