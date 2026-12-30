import asyncio
import logging
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlparse

import aiohttp
import aiosqlite
import discord

from bot.config import (
    NEWS_CHANNEL_ID,
    NEWS_FEEDS_BY_CATEGORY,
    NEWS_MAX_PER_RUN,
)
from bot.database.connection import DATABASE_PATH


logger = logging.getLogger("ArchKronosBot.News")
MAX_FEED_BYTES = 1_000_000
MAX_ITEMS_PER_FEED = 20


CATEGORY_LABELS = {
    "cybersecurity": "Cybersecurity",
    "innovation": "Innovation",
    "hackathons": "Hackathons",
}

CYBERSECURITY_KEYWORDS = re.compile(
    r"\b(?:cybersecurity|cyber security|infosec|ransomware|malware|"
    r"phishing|vulnerabilit(?:y|ies)|data breach|data breaches|"
    r"data leak|security breach|breach(?:es)?|cyberattack(?:s)?|"
    r"cyber attack(?:s)?|zero.day|exploit|credential theft|"
    r"supply.chain attack|hacks?)\b",
    re.IGNORECASE,
)
HACKATHON_KEYWORDS = re.compile(
    r"\b(?:hackathon|hackathons|hack day|innovation challenge|"
    r"startup competition|coding competition)\b",
    re.IGNORECASE,
)


def _classify_entry(title, summary, feed_category):
    """Prefer an article's subject over the broad category of its feed."""
    text = f"{title} {summary}"

    if HACKATHON_KEYWORDS.search(text):
        return "hackathons"

    if CYBERSECURITY_KEYWORDS.search(text):
        return "cybersecurity"

    return feed_category


class _HTMLTextExtractor(HTMLParser):
    """Convert an HTML fragment into plain text."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []

    def handle_data(self, data):
        text = data.strip()
        if text:
            self.parts.append(text)


def _plain_text(value):
    if not value:
        return ""

    parser = _HTMLTextExtractor()
    try:
        parser.feed(value)
        parser.close()
        return " ".join(" ".join(parser.parts).split())
    except Exception:
        return " ".join(value.split())


def _local_name(tag):
    return tag.rsplit("}", 1)[-1].lower()


def _child_value(element, names):
    for child in list(element):
        if _local_name(child.tag) not in names:
            continue

        if _local_name(child.tag) == "link":
            href = child.attrib.get("href", "").strip()
            if href:
                return href

        value = "".join(child.itertext()).strip()
        if value:
            return value

    return ""


def _valid_http_url(value):
    if not value:
        return False

    parsed = urlparse(value.strip())
    return (
        parsed.scheme in {"http", "https"}
        and bool(parsed.netloc)
        and not parsed.username
        and not parsed.password
    )


def _parse_feed(xml_content, fallback_source, category):
    root = ET.fromstring(xml_content)

    feed_title = ""
    for element in root.iter():
        if _local_name(element.tag) == "title":
            feed_title = "".join(element.itertext()).strip()
            if feed_title:
                break

    source = feed_title or fallback_source
    entries = []

    for element in root.iter():
        if _local_name(element.tag) not in {"item", "entry"}:
            continue

        title = _child_value(element, {"title"})
        link = _child_value(element, {"link"})

        if not _valid_http_url(link):
            link = _child_value(element, {"guid", "id"})

        if not title or not _valid_http_url(link):
            continue

        summary = _child_value(
            element,
            {"description", "summary", "content", "encoded"},
        )

        entries.append(
            {
                "title": _plain_text(title)[:250],
                "url": link.strip(),
                "summary": _plain_text(summary)[:700],
                "source": source[:150],
                "category": _classify_entry(title, summary, category),
            }
        )

        if len(entries) >= MAX_ITEMS_PER_FEED:
            break

    return entries


class NewsService:
    """Fetch configured RSS/Atom feeds and publish unseen items."""

    def __init__(self, bot):
        self.bot = bot
        self._publish_lock = asyncio.Lock()

    async def initialize(self):
        async with aiosqlite.connect(DATABASE_PATH) as database:
            await database.execute(
                """
                CREATE TABLE IF NOT EXISTS published_news (
                    url TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL DEFAULT 'cybersecurity',
                    published_to_discord_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    delivery_status TEXT NOT NULL DEFAULT 'published',
                    claim_started_at TEXT
                )
                """
            )

            # Migrate databases created by earlier versions without resetting
            # their published URLs. Existing rows remain marked as published.
            cursor = await database.execute("PRAGMA table_info(published_news)")
            columns = {row[1] for row in await cursor.fetchall()}

            if "category" not in columns:
                await database.execute(
                    "ALTER TABLE published_news "
                    "ADD COLUMN category TEXT NOT NULL DEFAULT 'cybersecurity'"
                )

            if "delivery_status" not in columns:
                await database.execute(
                    "ALTER TABLE published_news "
                    "ADD COLUMN delivery_status TEXT NOT NULL DEFAULT 'published'"
                )

            if "claim_started_at" not in columns:
                await database.execute(
                    "ALTER TABLE published_news ADD COLUMN claim_started_at TEXT"
                )

            await database.commit()

    async def _fetch_feed(self, session, feed_url, category):
        parsed = urlparse(feed_url)

        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            logger.warning("Ignored invalid %s feed URL.", category)
            return []

        try:
            async with session.get(
                feed_url,
                allow_redirects=True,
                max_redirects=3,
            ) as response:
                response.raise_for_status()
                content = await response.content.read(MAX_FEED_BYTES + 1)

            if len(content) > MAX_FEED_BYTES:
                logger.warning("%s feed exceeded the size limit.", category)
                return []

            return _parse_feed(
                content,
                parsed.hostname or "Unknown source",
                category,
            )

        except (
            aiohttp.ClientError,
            asyncio.TimeoutError,
            ET.ParseError,
            ValueError,
        ):
            logger.exception("Could not read a %s feed.", category)
            return []

    async def _claim_entry(self, database, entry):
        """
        Atomically reserve an URL before sending it to Discord.

        BEGIN IMMEDIATE serializes reservations across bot processes sharing
        the same SQLite database. A stale reservation is retried after 15 min.
        """
        await database.execute("BEGIN IMMEDIATE")

        cursor = await database.execute(
            """
            SELECT delivery_status, claim_started_at
            FROM published_news
            WHERE url = ?
            """,
            (entry["url"],),
        )
        row = await cursor.fetchone()

        if row is not None:
            delivery_status, claim_started_at = row

            if delivery_status == "published":
                await database.commit()
                return False

            if delivery_status == "pending" and claim_started_at:
                cursor = await database.execute(
                    """
                    SELECT
                        julianday('now') - julianday(?) < (15.0 / 1440.0)
                    """,
                    (claim_started_at,),
                )
                claim_is_recent = bool((await cursor.fetchone())[0])

                if claim_is_recent:
                    await database.commit()
                    return False

            await database.execute(
                """
                UPDATE published_news
                SET title = ?,
                    source = ?,
                    category = ?,
                    delivery_status = 'pending',
                    claim_started_at = CURRENT_TIMESTAMP
                WHERE url = ?
                """,
                (
                    entry["title"],
                    entry["source"],
                    entry["category"],
                    entry["url"],
                ),
            )
        else:
            await database.execute(
                """
                INSERT INTO published_news (
                    url,
                    title,
                    source,
                    category,
                    delivery_status,
                    claim_started_at
                )
                VALUES (?, ?, ?, ?, 'pending', CURRENT_TIMESTAMP)
                """,
                (
                    entry["url"],
                    entry["title"],
                    entry["source"],
                    entry["category"],
                ),
            )

        await database.commit()
        return True

    async def _mark_published(self, database, entry):
        await database.execute(
            """
            UPDATE published_news
            SET title = ?,
                source = ?,
                category = ?,
                delivery_status = 'published',
                published_to_discord_at = CURRENT_TIMESTAMP,
                claim_started_at = NULL
            WHERE url = ?
            """,
            (
                entry["title"],
                entry["source"],
                entry["category"],
                entry["url"],
            ),
        )
        await database.commit()

    async def _release_claim(self, database, url):
        """Allow a failed Discord delivery to be retried on the next run."""
        await database.execute(
            """
            DELETE FROM published_news
            WHERE url = ? AND delivery_status = 'pending'
            """,
            (url,),
        )
        await database.commit()

    async def publish_new_entries(self):
        configured_feed_count = sum(
            len(urls) for _, urls in NEWS_FEEDS_BY_CATEGORY
        )

        if not NEWS_CHANNEL_ID or configured_feed_count == 0:
            logger.info(
                "News publishing is disabled: configure NEWS_CHANNEL_ID "
                "and at least one category feed."
            )
            return 0

        async with self._publish_lock:
            channel = self.bot.get_channel(NEWS_CHANNEL_ID)

            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(NEWS_CHANNEL_ID)
                except (
                    discord.NotFound,
                    discord.Forbidden,
                    discord.HTTPException,
                ):
                    logger.exception("Could not access the configured news channel.")
                    return 0

            if not hasattr(channel, "send"):
                logger.error("The configured news destination is not messageable.")
                return 0

            timeout = aiohttp.ClientTimeout(total=15)
            headers = {
                "User-Agent": "ArchKronosBot/1.0 (community news reader)"
            }

            sent_count = 0

            async with aiohttp.ClientSession(
                timeout=timeout,
                headers=headers,
            ) as session:
                async with aiosqlite.connect(DATABASE_PATH) as database:
                    for category, feed_urls in NEWS_FEEDS_BY_CATEGORY:
                        for feed_url in feed_urls:
                            entries = await self._fetch_feed(
                                session,
                                feed_url,
                                category,
                            )

                            for entry in entries:
                                if sent_count >= NEWS_MAX_PER_RUN:
                                    return sent_count

                                if not await self._claim_entry(database, entry):
                                    continue

                                description = (
                                    entry["summary"]
                                    or "Open the original source to read the full item."
                                )

                                embed = discord.Embed(
                                    title=discord.utils.escape_markdown(
                                        entry["title"]
                                    ),
                                    url=entry["url"],
                                    description=discord.utils.escape_markdown(
                                        description
                                    ),
                                    color=discord.Color.dark_red(),
                                )
                                embed.add_field(
                                    name="Topic",
                                    value=CATEGORY_LABELS.get(
                                        entry["category"],
                                        entry["category"].title(),
                                    ),
                                    inline=True,
                                )
                                embed.set_footer(
                                    text=(
                                        f"Source: {entry['source']} "
                                        "| ArchKronos Community Watch"
                                    )
                                )

                                try:
                                    await channel.send(
                                        embed=embed,
                                        allowed_mentions=discord.AllowedMentions.none(),
                                    )
                                except discord.HTTPException:
                                    logger.exception(
                                        "Could not publish news item: %s",
                                        entry["url"],
                                    )
                                    await self._release_claim(database, entry["url"])
                                    continue

                                await self._mark_published(database, entry)
                                sent_count += 1
                                logger.info(
                                    "Published %s item from %s: %s",
                                    entry["category"],
                                    entry["source"],
                                    entry["title"],
                                )

            return sent_count
