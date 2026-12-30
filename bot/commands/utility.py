
import logging
from datetime import datetime, timedelta, timezone

import aiosqlite
import discord

from discord import app_commands
from discord.ext import commands, tasks

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


logger = logging.getLogger("ArchKronosBot.Utilities")

MANAGEMENT_ROLES = {"founder", "leader"}

MESSAGES = {
    "fr": {
        "server": "Cette commande doit être utilisée sur le serveur.",
        "register": "Inscris-toi d'abord avec `/team register`.",
        "manager": "Seuls les Founder et Team Leader peuvent attribuer des tâches.",
        "added": "Tâche créée avec succès !",
        "no_tasks": "Aucune tâche trouvée.",
        "completed": "Tâche terminée !",
        "forbidden": "Tu ne peux pas modifier cette tâche.",
        "invalid_title": "Le titre doit contenir entre 1 et 100 caractères.",
        "invalid_description": "La description ne peut pas dépasser 1000 caractères.",
        "target_missing": "Ce membre doit d'abord s'enregistrer.",
        "reminder_added": "Rappel programmé avec succès !",
        "reminder_cancelled": "Rappel annulé.",
        "no_reminders": "Aucun rappel en attente.",
        "reminder_missing": "Rappel introuvable ou déjà traité.",
        "invalid_minutes": "Le délai doit être compris entre 1 minute et 30 jours.",
        "message_length": "Le message doit contenir entre 1 et 500 caractères.",
        "dm_failed": "Impossible de t'envoyer le rappel en message privé.",
    },
    "en": {
        "server": "This command must be used in a server.",
        "register": "Register first using `/team register`.",
        "manager": "Only Founders and Team Leaders can assign tasks.",
        "added": "Task created successfully!",
        "no_tasks": "No tasks found.",
        "completed": "Task completed!",
        "forbidden": "You cannot modify this task.",
        "invalid_title": "Title must contain between 1 and 100 characters.",
        "invalid_description": "Description cannot exceed 1000 characters.",
        "target_missing": "This member must register first.",
        "reminder_added": "Reminder scheduled successfully!",
        "reminder_cancelled": "Reminder cancelled.",
        "no_reminders": "No pending reminders.",
        "reminder_missing": "Reminder not found or already processed.",
        "invalid_minutes": "Delay must be between 1 minute and 30 days.",
        "message_length": "Message must contain between 1 and 500 characters.",
        "dm_failed": "Unable to send your reminder by direct message.",
    },
}


def text(key):
    language = DEFAULT_LANGUAGE if DEFAULT_LANGUAGE in MESSAGES else "fr"
    return MESSAGES[language][key]


class UtilityCommands(commands.Cog):

    todo = app_commands.Group(
        name="todo",
        description="Manage ArchKronos team tasks",
    )

    remind = app_commands.Group(
        name="remind",
        description="Manage personal reminders",
    )

    def __init__(self, bot):
        self.bot = bot
        self.reminder_worker.start()

    def cog_unload(self):
        self.reminder_worker.cancel()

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

    async def check_member(self, interaction):

        if interaction.guild is None:
            await interaction.response.send_message(
                text("server"),
                ephemeral=True,
            )
            return False

        role = await self.get_role(interaction.user.id)

        if role is None:
            await interaction.response.send_message(
                text("register"),
                ephemeral=True,
            )
            return False

        return True

    # ==============================================
    # REMINDER WORKER
    # ==============================================

    @tasks.loop(seconds=15)
    async def reminder_worker(self):

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT id, discord_id, message
                FROM reminders
                WHERE status = 'pending'
                  AND remind_at <= strftime('%Y-%m-%d %H:%M:%S', 'now')
                ORDER BY remind_at ASC
                LIMIT 25
                """
            )
            reminders = await cursor.fetchall()

        for reminder_id, discord_id, reminder_message in reminders:

            try:
                user = self.bot.get_user(int(discord_id))

                if user is None:
                    user = await self.bot.fetch_user(int(discord_id))

                await user.send(
                    f"⏰ **ARCHKRONOS — REMINDER**\n\n"
                    f"{reminder_message}"
                )

                async with aiosqlite.connect(DATABASE_PATH) as database:
                    await database.execute(
                        """
                        UPDATE reminders
                        SET status = 'sent'
                        WHERE id = ? AND status = 'pending'
                        """,
                        (reminder_id,),
                    )
                    await database.commit()

                logger.info("Reminder %s delivered.", reminder_id)

            except (discord.Forbidden, discord.HTTPException, ValueError):
                logger.exception(
                    "Could not deliver reminder %s.",
                    reminder_id,
                )

                async with aiosqlite.connect(DATABASE_PATH) as database:
                    await database.execute(
                        """
                        UPDATE reminders
                        SET status = 'cancelled'
                        WHERE id = ? AND status = 'pending'
                        """,
                        (reminder_id,),
                    )
                    await database.commit()

    @reminder_worker.before_loop
    async def before_reminder_worker(self):
        await self.bot.wait_until_ready()

    # ==============================================
    # TODO ADD
    # ==============================================

    @todo.command(
        name="add",
        description="Create a team task",
    )
    @app_commands.describe(
        title="Task title",
        description="Task description",
        assigned_to="Optional registered team member",
    )
    async def todo_add(
        self,
        interaction: discord.Interaction,
        title: str,
        description: str = "",
        assigned_to: discord.Member | None = None,
    ):

        if not await self.check_member(interaction):
            return

        title = title.strip()
        description = description.strip()

        if not title or len(title) > 100:
            await interaction.response.send_message(
                text("invalid_title"),
                ephemeral=True,
            )
            return

        if len(description) > 1000:
            await interaction.response.send_message(
                text("invalid_description"),
                ephemeral=True,
            )
            return

        target = assigned_to or interaction.user

        if assigned_to and assigned_to.id != interaction.user.id:

            role = await self.get_role(interaction.user.id)

            if role not in MANAGEMENT_ROLES:
                await interaction.response.send_message(
                    text("manager"),
                    ephemeral=True,
                )
                return

        target_role = await self.get_role(target.id)

        if target_role is None:
            await interaction.response.send_message(
                text("target_missing"),
                ephemeral=True,
            )
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                INSERT INTO todo_items (
                    title,
                    description,
                    created_by,
                    assigned_to
                )
                VALUES (?, ?, ?, ?)
                """,
                (
                    title,
                    description,
                    str(interaction.user.id),
                    str(target.id),
                ),
            )

            task_id = cursor.lastrowid
            await database.commit()

        await interaction.response.send_message(
            f"♛ **ARCHKRONOS — TASK CREATED**\n"
            f"**ID:** `{task_id}`\n"
            f"**Title:** {title}\n"
            f"**Assigned to:** {target.mention}\n"
            f"{text('added')}",
            ephemeral=True,
        )

    # ==============================================
    # TODO LIST
    # ==============================================

    @todo.command(
        name="list",
        description="List team tasks",
    )
    @app_commands.describe(
        status="Filter tasks by status",
    )
    @app_commands.choices(
        status=[
            app_commands.Choice(name="All", value="all"),
            app_commands.Choice(name="Open", value="open"),
            app_commands.Choice(name="Done", value="done"),
        ]
    )
    async def todo_list(
        self,
        interaction: discord.Interaction,
        status: app_commands.Choice[str] | None = None,
    ):

        if not await self.check_member(interaction):
            return

        selected_status = status.value if status else "open"

        async with aiosqlite.connect(DATABASE_PATH) as database:

            if selected_status == "all":
                cursor = await database.execute(
                    """
                    SELECT id, title, assigned_to, created_by,
                           is_done, created_at
                    FROM todo_items
                    ORDER BY is_done ASC, id DESC
                    LIMIT 20
                    """
                )
            else:
                cursor = await database.execute(
                    """
                    SELECT id, title, assigned_to, created_by,
                           is_done, created_at
                    FROM todo_items
                    WHERE is_done = ?
                    ORDER BY id DESC
                    LIMIT 20
                    """,
                    (1 if selected_status == "done" else 0,),
                )

            tasks_list = await cursor.fetchall()

        if not tasks_list:
            await interaction.response.send_message(
                text("no_tasks"),
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="ARCHKRONOS - TEAM TASKS",
            color=discord.Color.dark_red(),
        )

        for task_id, title, assigned_to, created_by, is_done, created_at in tasks_list:

            status_label = "Done" if is_done else "Open"

            embed.add_field(
                name=f"#{task_id} - {title}",
                value=(
                    f"**Status:** {status_label}\n"
                    f"**Assigned to:** <@{assigned_to}>\n"
                    f"**Created by:** <@{created_by}>\n"
                    f"**Created:** {created_at}"
                ),
                inline=False,
            )

        embed.set_footer(
            text=f"{len(tasks_list)} tasks displayed (maximum 20)"
        )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ==============================================
    # TODO DONE
    # ==============================================

    @todo.command(
        name="done",
        description="Mark a task as completed",
    )
    @app_commands.describe(
        task_id="Task ID",
    )
    async def todo_done(
        self,
        interaction: discord.Interaction,
        task_id: app_commands.Range[int, 1, 2147483647],
    ):

        if not await self.check_member(interaction):
            return

        role = await self.get_role(interaction.user.id)

        async with aiosqlite.connect(DATABASE_PATH) as database:

            cursor = await database.execute(
                """
                SELECT assigned_to, created_by, is_done
                FROM todo_items
                WHERE id = ?
                """,
                (task_id,),
            )

            task = await cursor.fetchone()

            if task is None:
                await interaction.response.send_message(
                    text("no_tasks"),
                    ephemeral=True,
                )
                return

            assigned_to, created_by, is_done = task

            permitted = (
                str(interaction.user.id) == assigned_to
                or str(interaction.user.id) == created_by
                or role in MANAGEMENT_ROLES
            )

            if not permitted:
                await interaction.response.send_message(
                    text("forbidden"),
                    ephemeral=True,
                )
                return

            if is_done:
                await interaction.response.send_message(
                    "This task is already completed.",
                    ephemeral=True,
                )
                return

            await database.execute(
                """
                UPDATE todo_items
                SET is_done = 1
                WHERE id = ?
                """,
                (task_id,),
            )

            await database.commit()

        await interaction.response.send_message(
            f"♛ **TASK #{task_id}**\n{text('completed')}",
            ephemeral=True,
        )

    # ==============================================
    # REMINDER ADD
    # ==============================================

    @remind.command(
        name="add",
        description="Schedule a personal reminder",
    )
    @app_commands.describe(
        reminder_message="Reminder message",
        minutes="Delay in minutes (1 to 43200)",
    )
    async def remind_add(
        self,
        interaction: discord.Interaction,
        reminder_message: str,
        minutes: app_commands.Range[int, 1, 43200],
    ):

        if not await self.check_member(interaction):
            return

        reminder_message = reminder_message.strip()

        if not reminder_message or len(reminder_message) > 500:
            await interaction.response.send_message(
                text("message_length"),
                ephemeral=True,
            )
            return

        remind_at = (
            datetime.now(timezone.utc) + timedelta(minutes=minutes)
        ).strftime("%Y-%m-%d %H:%M:%S")

        async with aiosqlite.connect(DATABASE_PATH) as database:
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
                    reminder_message,
                    remind_at,
                ),
            )

            reminder_id = cursor.lastrowid
            await database.commit()

        await interaction.response.send_message(
            f"⏰ **ARCHKRONOS — REMINDER CREATED**\n"
            f"**ID:** `{reminder_id}`\n"
            f"**Message:** {reminder_message}\n"
            f"**Scheduled:** {remind_at} UTC\n"
            f"{text('reminder_added')}",
            ephemeral=True,
        )

    # ==============================================
    # REMINDER LIST
    # ==============================================

    @remind.command(
        name="list",
        description="List your pending reminders",
    )
    async def remind_list(
        self,
        interaction: discord.Interaction,
    ):

        if not await self.check_member(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                SELECT id, message, remind_at
                FROM reminders
                WHERE discord_id = ?
                  AND status = 'pending'
                ORDER BY remind_at ASC
                LIMIT 20
                """,
                (str(interaction.user.id),),
            )

            reminders = await cursor.fetchall()

        if not reminders:
            await interaction.response.send_message(
                text("no_reminders"),
                ephemeral=True,
            )
            return

        embed = discord.Embed(
            title="ARCHKRONOS - YOUR REMINDERS",
            color=discord.Color.dark_red(),
        )

        for reminder_id, reminder_message, remind_at in reminders:
            embed.add_field(
                name=f"Reminder #{reminder_id}",
                value=(
                    f"**Message:** {reminder_message}\n"
                    f"**Scheduled:** {remind_at} UTC"
                ),
                inline=False,
            )

        await interaction.response.send_message(
            embed=embed,
            ephemeral=True,
        )

    # ==============================================
    # REMINDER CANCEL
    # ==============================================

    @remind.command(
        name="cancel",
        description="Cancel one of your pending reminders",
    )
    @app_commands.describe(
        reminder_id="Reminder ID",
    )
    async def remind_cancel(
        self,
        interaction: discord.Interaction,
        reminder_id: app_commands.Range[int, 1, 2147483647],
    ):

        if not await self.check_member(interaction):
            return

        async with aiosqlite.connect(DATABASE_PATH) as database:
            cursor = await database.execute(
                """
                UPDATE reminders
                SET status = 'cancelled'
                WHERE id = ?
                  AND discord_id = ?
                  AND status = 'pending'
                """,
                (
                    reminder_id,
                    str(interaction.user.id),
                ),
            )

            await database.commit()

            cancelled = cursor.rowcount

        if cancelled == 0:
            await interaction.response.send_message(
                text("reminder_missing"),
                ephemeral=True,
            )
            return

        await interaction.response.send_message(
            f"Reminder #{reminder_id}: {text('reminder_cancelled')}",
            ephemeral=True,
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(UtilityCommands(bot))
