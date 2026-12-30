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


NEWS_CHANNEL_ID_RAW = os.getenv("NEWS_CHANNEL_ID", "").strip()

if NEWS_CHANNEL_ID_RAW:
    try:
        NEWS_CHANNEL_ID = int(NEWS_CHANNEL_ID_RAW)
        if NEWS_CHANNEL_ID <= 0:
            raise ValueError
    except ValueError as exc:
        raise RuntimeError(
            "NEWS_CHANNEL_ID doit être un identifiant Discord numérique valide."
        ) from exc
else:
    NEWS_CHANNEL_ID = None


def _read_feed_list(variable_name):
    return tuple(
        feed.strip()
        for feed in os.getenv(variable_name, "").split(",")
        if feed.strip()
    )


NEWS_FEEDS_BY_CATEGORY = (
    ("cybersecurity", _read_feed_list("CYBERSECURITY_FEEDS")),
    ("innovation", _read_feed_list("INNOVATION_FEEDS")),
    ("hackathons", _read_feed_list("HACKATHON_FEEDS")),
)

try:
    NEWS_INTERVAL_MINUTES = int(
        os.getenv("NEWS_INTERVAL_MINUTES", "60").strip()
    )
except ValueError as exc:
    raise RuntimeError("NEWS_INTERVAL_MINUTES doit être un nombre entier.") from exc

if not 15 <= NEWS_INTERVAL_MINUTES <= 1440:
    raise RuntimeError(
        "NEWS_INTERVAL_MINUTES doit être compris entre 15 et 1440."
    )

try:
    NEWS_MAX_PER_RUN = int(
        os.getenv("NEWS_MAX_PER_RUN", "5").strip()
    )
except ValueError as exc:
    raise RuntimeError("NEWS_MAX_PER_RUN doit être un nombre entier.") from exc

if not 1 <= NEWS_MAX_PER_RUN <= 10:
    raise RuntimeError("NEWS_MAX_PER_RUN doit être compris entre 1 et 10.")
