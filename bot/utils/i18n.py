import aiosqlite

from bot.config import DEFAULT_LANGUAGE
from bot.database.connection import DATABASE_PATH


async def get_user_language(discord_id: int | str) -> str:
    """
    Return the saved language for a Discord user.
    Fall back to the default language when no preference exists.
    """

    async with aiosqlite.connect(DATABASE_PATH) as database:
        cursor = await database.execute(
            """
            SELECT language
            FROM user_preferences
            WHERE discord_id = ?
            """,
            (str(discord_id),),
        )

        row = await cursor.fetchone()

    if row and row[0] in ("fr", "en"):
        return row[0]

    if DEFAULT_LANGUAGE in ("fr", "en"):
        return DEFAULT_LANGUAGE

    return "fr"


def translate(language: str, messages: dict, key: str) -> str:
    """
    Retrieve a translated message with a safe fallback.
    """

    selected_language = language if language in ("fr", "en") else "fr"

    language_messages = messages.get(selected_language, {})
    fallback_messages = messages.get("fr", {})

    return language_messages.get(
        key,
        fallback_messages.get(key, key),
    )