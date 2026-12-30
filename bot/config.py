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
