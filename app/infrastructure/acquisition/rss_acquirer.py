"""Strategy: RSS-based content acquisition.

Uses feedparser to parse feeds and trafilatura for full-text extraction.
Respects per-source rate limits via a simple in-memory token-bucket.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import List
from urllib.parse import urlparse

import feedparser  # type: ignore[import-untyped]
import trafilatura  # type: ignore[import-untyped]
import httpx

from app.domain.entities import Article, Source
from app.domain.ports import ContentAcquirer
from app.domain.value_objects import ContentHash, NormalizedURL, Tag

logger = logging.getLogger(__name__)

# Seconds between requests to the same domain
RATE_LIMIT_INTERVAL = 2.0

# Map common system-design keywords → Tag enum for auto-tagging
_KEYWORD_TAG_MAP: dict[str, Tag] = {
    "distributed": Tag.DISTRIBUTED_SYSTEMS,
    "scalab": Tag.SCALABILITY,
    "cach": Tag.CACHING,
    "consistency": Tag.CONSISTENCY,
    "cap theorem": Tag.CAP_THEOREM,
    "queue": Tag.QUEUES,
    "database": Tag.DATABASES,
    "microservice": Tag.MICROSERVICES,
    "sre": Tag.SRE,
}


def _auto_tag(text: str) -> List[Tag]:
    lower = text.lower()
    return list({tag for kw, tag in _KEYWORD_TAG_MAP.items() if kw in lower})


class RSSAcquirer(ContentAcquirer):
    """Acquires articles from RSS/Atom feeds."""

    def __init__(self) -> None:
        # last-request timestamps keyed by domain
        self._last_request: dict[str, float] = {}

    async def acquire(self, sources: List[Source]) -> List[Article]:
        articles: List[Article] = []
        for source in sources:
            if source.source_type != "rss":
                continue
            try:
                fetched = await self._fetch_feed(source)
                articles.extend(fetched)
            except Exception as exc:  # noqa: BLE001
                logger.error("RSS fetch failed for source '%s': %s", source.name, exc)
        return articles

    # -- private ---------------------------------------------------------------

    async def _rate_limit(self, domain: str) -> None:
        last = self._last_request.get(domain, 0.0)
        elapsed = time.monotonic() - last
        if elapsed < RATE_LIMIT_INTERVAL:
            await asyncio.sleep(RATE_LIMIT_INTERVAL - elapsed)
        self._last_request[domain] = time.monotonic()

    async def _fetch_feed(self, source: Source) -> List[Article]:
        domain = urlparse(source.url).hostname or source.url
        await self._rate_limit(domain)

        # feedparser can handle both URLs and raw XML; we fetch ourselves
        # to honour rate limiting and timeouts
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(source.url)
            resp.raise_for_status()

        feed = feedparser.parse(resp.text)
        articles: List[Article] = []

        for entry in feed.entries:
            article = await self._entry_to_article(entry, source)
            if article:
                articles.append(article)

        logger.info("RSS '%s': parsed %d entries → %d articles.", source.name, len(feed.entries), len(articles))
        return articles

    async def _entry_to_article(self, entry: object, source: Source) -> Article | None:
        canonical = getattr(entry, "link", None)
        if not canonical:
            return None

        title = getattr(entry, "title", "")
        summary = getattr(entry, "summary", "") or ""
        # Strip HTML tags from summary (simple approach)
        import re
        summary_clean = re.sub(r"<[^>]+>", "", summary).strip()

        # Try to extract full text for content_hash
        body_text = await self._extract_body(canonical)

        # Use summary for tagging if no full body
        tag_source = body_text or summary_clean or title
        tags = _auto_tag(tag_source)

        normalized = NormalizedURL(canonical).value
        content_hash = ContentHash(body_text).value if body_text else ContentHash(title + summary_clean).value

        published = getattr(entry, "published_parsed", None)
        from datetime import datetime
        pub_date = datetime(*published[:6]) if published else None

        author = None
        if hasattr(entry, "author"):
            author = entry.author

        return Article(
            id=None,
            canonical_url=canonical,
            normalized_url=normalized,
            title=title,
            author=author,
            site=source.name,
            published_date=pub_date,
            summary=summary_clean[:500],  # cap length
            tags=tags,
            content_hash=content_hash,
        )

    @staticmethod
    async def _extract_body(url: str) -> str | None:
        """Best-effort full-text extraction via trafilatura."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
            return trafilatura.extract(resp.text)
        except Exception as exc:  # noqa: BLE001
            logger.debug("trafilatura extraction failed for %s: %s", url, exc)
            return None
