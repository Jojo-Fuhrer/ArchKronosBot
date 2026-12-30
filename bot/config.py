import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_ROOT / ".env")

DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()

GUILD_ID_RAW = os.getenv("GUILD_ID", "").strip()

DEFAULT_LANGUAGE = os.getenv("DEFAULT_LANGUAGE", "fr").lower().strip()

if not DISCORD_TOKEN or DISCORD_TOKEN == "YOUR_BOT_TOKEN":
    raise RuntimeError("DISCORD_TOKEN manquant. Configure ton fichier .env.")

if GUILD_ID_RAW:
    try:
        GUILD_ID = int(GUILD_ID_RAW)
    except ValueError as exc:
        raise RuntimeError("GUILD_ID doit être un identifiant numérique valide.") from exc
else:
    GUILD_ID = None

if DEFAULT_LANGUAGE not in ("fr", "en"):
    DEFAULT_LANGUAGE = "fr"


CYBER_NEWS_CHANNEL_ID_RAW = os.getenv("CYBER_NEWS_CHANNEL_ID", "").strip()

if CYBER_NEWS_CHANNEL_ID_RAW:
    try:
        CYBER_NEWS_CHANNEL_ID = int(CYBER_NEWS_CHANNEL_ID_RAW)
        if CYBER_NEWS_CHANNEL_ID <= 0:
            raise ValueError
    except ValueError as exc:
        raise RuntimeError(
            "CYBER_NEWS_CHANNEL_ID doit être un identifiant Discord numérique valide."
        ) from exc
else:
    CYBER_NEWS_CHANNEL_ID = None

CYBER_NEWS_FEEDS = tuple(
    feed.strip()
    for feed in os.getenv("CYBER_NEWS_FEEDS", "").split(",")
    if feed.strip()
)

try:
    CYBER_NEWS_INTERVAL_MINUTES = int(
        os.getenv("CYBER_NEWS_INTERVAL_MINUTES", "60").strip()
    )
except ValueError as exc:
    raise RuntimeError(
        "CYBER_NEWS_INTERVAL_MINUTES doit être un nombre entier."
    ) from exc

if not 15 <= CYBER_NEWS_INTERVAL_MINUTES <= 1440:
    raise RuntimeError(
        "CYBER_NEWS_INTERVAL_MINUTES doit être compris entre 15 et 1440."
    )

try:
    CYBER_NEWS_MAX_PER_RUN = int(
        os.getenv("CYBER_NEWS_MAX_PER_RUN", "5").strip()
    )
except ValueError as exc:
    raise RuntimeError(
        "CYBER_NEWS_MAX_PER_RUN doit être un nombre entier."
    ) from exc

if not 1 <= CYBER_NEWS_MAX_PER_RUN <= 10:
    raise RuntimeError(
        "CYBER_NEWS_MAX_PER_RUN doit être compris entre 1 et 10."
    )
