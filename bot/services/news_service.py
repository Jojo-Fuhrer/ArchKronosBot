import asyncio
import logging
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.parse import urlparse

import aiohttp
import aiosqlite
import discord

from bot.config import (
    CYBER_NEWS_CHANNEL_ID,
    CYBER_NEWS_FEEDS,
    CYBER_NEWS_MAX_PER_RUN,
)
from bot.database.connection import DATABASE_PATH


logger = logging.getLogger("ArchKronosBot.CyberNews")
MAX_FEED_BYTES = 1_000_000
MAX_ITEMS_PER_FEED = 20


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


def _parse_feed(xml_content, fallback_source):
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
            }
        )

        if len(entries) >= MAX_ITEMS_PER_FEED:
            break

    return entries


class CyberNewsService:
    """Fetch configured RSS/Atom feeds and publish unseen articles."""

    def __init__(self, bot):
        self.bot = bot
        self._publish_lock = asyncio.Lock()

    async def initialize(self):
        async with aiosqlite.connect(DATABASE_PATH) as database:
            await database.execute(
                """
                CREATE TABLE IF NOT EXISTS published_cyber_news (
                    url TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    source TEXT NOT NULL DEFAULT '',
                    published_to_discord_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            await database.commit()

    async def _fetch_feed(self, session, feed_url):
        parsed = urlparse(feed_url)

        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            logger.warning("Ignored invalid news feed URL: %s", feed_url)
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
                logger.warning("News feed exceeded the size limit: %s", feed_url)
                return []

            return _parse_feed(content, parsed.hostname or "Unknown source")

        except (aiohttp.ClientError, asyncio.TimeoutError, ET.ParseError, ValueError):
            logger.exception("Could not read cyber news feed: %s", feed_url)
            return []

    async def _was_published(self, database, url):
        cursor = await database.execute(
            "SELECT 1 FROM published_cyber_news WHERE url = ?",
            (url,),
        )
        return await cursor.fetchone() is not None

    async def _mark_published(self, database, entry):
        await database.execute(
            """
            INSERT OR IGNORE INTO published_cyber_news (url, title, source)
            VALUES (?, ?, ?)
            """,
            (entry["url"], entry["title"], entry["source"]),
        )
        await database.commit()

    async def publish_new_entries(self):
        if not CYBER_NEWS_CHANNEL_ID or not CYBER_NEWS_FEEDS:
            logger.info(
                "Cyber News is disabled: configure CYBER_NEWS_CHANNEL_ID and CYBER_NEWS_FEEDS."
            )
            return 0

        async with self._publish_lock:
            channel = self.bot.get_channel(CYBER_NEWS_CHANNEL_ID)

            if channel is None:
                try:
                    channel = await self.bot.fetch_channel(CYBER_NEWS_CHANNEL_ID)
                except (discord.NotFound, discord.Forbidden, discord.HTTPException):
                    logger.exception(
                        "Could not access the configured Cyber News channel."
                    )
                    return 0

            if not hasattr(channel, "send"):
                logger.error("The configured Cyber News destination is not messageable.")
                return 0

            timeout = aiohttp.ClientTimeout(total=15)
            headers = {
                "User-Agent": "ArchKronosBot/1.0 (Cybersecurity community news reader)"
            }

            sent_count = 0

            async with aiohttp.ClientSession(
                timeout=timeout,
                headers=headers,
            ) as session:
                async with aiosqlite.connect(DATABASE_PATH) as database:
                    for feed_url in CYBER_NEWS_FEEDS:
                        entries = await self._fetch_feed(session, feed_url)

                        for entry in entries:
                            if sent_count >= CYBER_NEWS_MAX_PER_RUN:
                                return sent_count

                            if await self._was_published(database, entry["url"]):
                                continue

                            description = (
                                entry["summary"]
                                or "Open the original source to read the full article."
                            )

                            embed = discord.Embed(
                                title=discord.utils.escape_markdown(entry["title"]),
                                url=entry["url"],
                                description=discord.utils.escape_markdown(description),
                                color=discord.Color.dark_red(),
                            )
                            embed.set_footer(
                                text=f"Source: {entry['source']} | ArchKronos Cyber Watch"
                            )

                            try:
                                await channel.send(
                                    embed=embed,
                                    allowed_mentions=discord.AllowedMentions.none(),
                                )
                            except discord.HTTPException:
                                logger.exception(
                                    "Could not publish cyber news item: %s",
                                    entry["url"],
                                )
                                continue

                            await self._mark_published(database, entry)
                            sent_count += 1
                            logger.info(
                                "Published cyber news item from %s: %s",
                                entry["source"],
                                entry["title"],
                            )

            return sent_count
