import os
from pathlib import Path

import aiosqlite


PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "archkronos.db"

DATABASE_PATH_RAW = os.getenv("DATABASE_PATH", "").strip()

if DATABASE_PATH_RAW:
    DATABASE_PATH = Path(DATABASE_PATH_RAW).expanduser()

    if not DATABASE_PATH.is_absolute():
        DATABASE_PATH = PROJECT_ROOT / DATABASE_PATH
else:
    DATABASE_PATH = DEFAULT_DATABASE_PATH

DATABASE_PATH = DATABASE_PATH.resolve()
DATABASE_DIRECTORY = DATABASE_PATH.parent


DATABASE_SCHEMA = """
CREATE TABLE IF NOT EXISTS team_members (
    discord_id TEXT PRIMARY KEY,
    display_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'specialist'
        CHECK (role IN ('founder', 'leader', 'operator', 'specialist')),
    specialty TEXT NOT NULL DEFAULT 'general',
    bio TEXT NOT NULL DEFAULT '',
    joined_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS ctf_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    starts_at TEXT,
    ends_at TEXT,
    status TEXT NOT NULL DEFAULT 'planned'
        CHECK (status IN ('planned', 'active', 'finished', 'cancelled')),
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS challenges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ctf_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL
        CHECK (category IN (
            'web', 'crypto', 'pwn', 'reverse',
            'forensics', 'osint', 'misc'
        )),
    difficulty TEXT NOT NULL DEFAULT 'medium'
        CHECK (difficulty IN ('easy', 'medium', 'hard', 'expert')),
    points INTEGER NOT NULL DEFAULT 0 CHECK (points >= 0),
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open'
        CHECK (status IN ('open', 'claimed', 'solved', 'closed')),
    assigned_to TEXT,
    expected_flag_hash TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (ctf_id) REFERENCES ctf_events(id)
        ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS flag_submissions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    challenge_id INTEGER NOT NULL,
    discord_id TEXT NOT NULL,
    flag_hash TEXT NOT NULL,
    is_correct INTEGER NOT NULL DEFAULT 0
        CHECK (is_correct IN (0, 1)),
    submitted_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (challenge_id) REFERENCES challenges(id)
        ON DELETE CASCADE,
    UNIQUE (challenge_id, discord_id, flag_hash)
);

CREATE TABLE IF NOT EXISTS knowledge_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    entry_type TEXT NOT NULL
        CHECK (entry_type IN ('note', 'writeup', 'resource')),
    title TEXT NOT NULL,
    content TEXT NOT NULL DEFAULT '',
    url TEXT NOT NULL DEFAULT '',
    author_id TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS todo_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    created_by TEXT NOT NULL,
    assigned_to TEXT,
    due_at TEXT,
    is_done INTEGER NOT NULL DEFAULT 0
        CHECK (is_done IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS reminders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    discord_id TEXT NOT NULL,
    message TEXT NOT NULL,
    remind_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'sent', 'cancelled')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS user_preferences (
    discord_id TEXT PRIMARY KEY,
    language TEXT NOT NULL DEFAULT 'fr'
        CHECK (language IN ('fr', 'en')),
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_ctf_events_status
ON ctf_events(status);

CREATE INDEX IF NOT EXISTS idx_challenges_ctf
ON challenges(ctf_id);

CREATE INDEX IF NOT EXISTS idx_challenges_status
ON challenges(status);

CREATE INDEX IF NOT EXISTS idx_submissions_challenge
ON flag_submissions(challenge_id);

CREATE INDEX IF NOT EXISTS idx_reminders_status
ON reminders(status, remind_at);

CREATE INDEX IF NOT EXISTS idx_todo_assigned
ON todo_items(assigned_to, is_done);
"""


async def initialize_database():
    """Create the database and initialize its tables."""

    DATABASE_DIRECTORY.mkdir(parents=True, exist_ok=True)

    async with aiosqlite.connect(DATABASE_PATH) as database:
        await database.execute("PRAGMA foreign_keys = ON")
        await database.execute("PRAGMA journal_mode = WAL")
        await database.executescript(DATABASE_SCHEMA)
        await database.commit()


async def get_connection():
    """Return an asynchronous connection to the database."""

    DATABASE_DIRECTORY.mkdir(parents=True, exist_ok=True)

    database = await aiosqlite.connect(DATABASE_PATH)
    database.row_factory = aiosqlite.Row

    await database.execute("PRAGMA foreign_keys = ON")

    return database
