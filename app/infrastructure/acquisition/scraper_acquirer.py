"""Strategy: Domain-crawl-based content acquisition.

Only crawls domains listed in the active Source table with source_type="crawl".
Strictly respects robots.txt and applies per-domain rate limiting.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import List, Optional, Set
from urllib.parse import urljoin, urlparse

import httpx
import trafilatura  # type: ignore[import-untyped]
from bs4 import BeautifulSoup

from app.domain.entities import Article, Source
from app.domain.ports import ContentAcquirer
from app.domain.value_objects import ContentHash, NormalizedURL
from app.infrastructure.acquisition.rss_acquirer import _auto_tag

logger = logging.getLogger(__name__)

RATE_LIMIT_INTERVAL = 3.0   # seconds between requests to same domain
MAX_PAGES_PER_SOURCE = 20   # crawl depth cap
MAX_RETRIES = 3


class RobotsTxtCache:
    """Simple in-memory cache of parsed robots.txt per domain."""

    def __init__(self) -> None:
        self._cache: dict[str, list[str]] = {}  # domain → list of disallowed prefixes

    async def is_allowed(self, url: str, client: httpx.AsyncClient) -> bool:
        parsed = urlparse(url)
        domain = parsed.hostname or ""
        if domain not in self._cache:
            await self._fetch_robots(domain, parsed.scheme, client)
        disallowed = self._cache.get(domain, [])
        return not any(parsed.path.startswith(prefix) for prefix in disallowed)

    async def _fetch_robots(self, domain: str, scheme: str, client: httpx.AsyncClient) -> None:
        robots_url = f"{scheme}://{domain}/robots.txt"
        try:
            resp = await client.get(robots_url, timeout=10.0)
            resp.raise_for_status()
            prefixes: list[str] = []
            for line in resp.text.splitlines():
                line = line.strip()
                if line.lower().startswith("disallow:"):
                    path = line.split(":", 1)[1].strip()
                    if path:
                        prefixes.append(path)
            self._cache[domain] = prefixes
        except Exception:  # noqa: BLE001
            # If robots.txt is unreachable, assume fully allowed
            self._cache[domain] = []


class ScraperAcquirer(ContentAcquirer):
    """Crawls whitelisted domains for article links, extracts + returns Articles."""

    def __init__(self) -> None:
        self._last_request: dict[str, float] = {}
        self._robots = RobotsTxtCache()
        self._has_run = False  # run-once guard (process lifetime)

    async def acquire(self, sources: List[Source]) -> List[Article]:
        if self._has_run:
            logger.info("ScraperAcquirer already ran this session — skipping.")
            return []

        articles: List[Article] = []
        for source in sources:
            if source.source_type != "crawl":
                continue
            try:
                fetched = await self._crawl_source(source)
                articles.extend(fetched)
            except Exception as exc:  # noqa: BLE001
                logger.error("Crawl failed for source '%s': %s", source.name, exc)

        self._has_run = True
        logger.info("ScraperAcquirer marked as done (run-once).")
        return articles

    # -- private ---------------------------------------------------------------

    async def _rate_limit(self, domain: str) -> None:
        last = self._last_request.get(domain, 0.0)
        elapsed = time.monotonic() - last
        if elapsed < RATE_LIMIT_INTERVAL:
            await asyncio.sleep(RATE_LIMIT_INTERVAL - elapsed)
        self._last_request[domain] = time.monotonic()

    async def _crawl_source(self, source: Source) -> List[Article]:
        base_url = source.url.rstrip("/")
        domain = urlparse(base_url).hostname or ""
        visited: Set[str] = set()
        articles: List[Article] = []
        queue = [base_url]

        async with httpx.AsyncClient(timeout=30.0) as client:
            while queue and len(visited) < MAX_PAGES_PER_SOURCE:
                url = queue.pop(0)
                if url in visited:
                    continue

                # robots.txt gate
                if not await self._robots.is_allowed(url, client):
                    logger.debug("robots.txt disallows %s — skipping.", url)
                    continue

                visited.add(url)
                await self._rate_limit(domain)

                html = await self._fetch_with_retries(client, url)
                if html is None:
                    continue

                # Extract article from this page
                article = self._extract_article(html, url, source)
                if article:
                    articles.append(article)

                # Discover more links on same domain
                new_links = self._extract_links(html, base_url, domain)
                queue.extend(link for link in new_links if link not in visited)

        logger.info("Crawl '%s': visited %d pages → %d articles.", source.name, len(visited), len(articles))
        return articles

    @staticmethod
    async def _fetch_with_retries(client: httpx.AsyncClient, url: str) -> Optional[str]:
        for attempt in range(1, MAX_RETRIES + 1):
            try:
                resp = await client.get(url)
                resp.raise_for_status()
                return resp.text
            except Exception as exc:  # noqa: BLE001
                logger.warning("Fetch attempt %d/%d for %s: %s", attempt, MAX_RETRIES, url, exc)
                if attempt < MAX_RETRIES:
                    await asyncio.sleep(1.0 * attempt)
        return None

    @staticmethod
    def _extract_article(html: str, url: str, source: Source) -> Optional[Article]:
        """Use trafilatura to decide if this page is an article worth keeping."""
        text = trafilatura.extract(html)
        if not text or len(text) < 200:
            # Too short — likely not a full article
            return None

        # Title: trafilatura or og:title fallback
        title = trafilatura.extract(html, include_comments=False) or ""
        soup = BeautifulSoup(html, "html.parser")
        og_title = soup.find("meta", {"property": "og:title"})
        title = og_title["content"].strip() if og_title and og_title.get("content") else (soup.title.string.strip() if soup.title else "Untitled")

        # Summary: first 2 sentences or og:description
        og_desc = soup.find("meta", {"property": "og:description"})
        summary = og_desc["content"].strip() if og_desc and og_desc.get("content") else text[:300]

        normalized = NormalizedURL(url).value
        content_hash = ContentHash(text).value
        tags = _auto_tag(text)

        return Article(
            id=None,
            canonical_url=url,
            normalized_url=normalized,
            title=title,
            author=None,
            site=source.name,
            published_date=None,
            summary=summary[:500],
            tags=tags,
            content_hash=content_hash,
        )

    @staticmethod
    def _extract_links(html: str, base_url: str, domain: str) -> List[str]:
        """Return all same-domain absolute links from the page."""
        soup = BeautifulSoup(html, "html.parser")
        links: List[str] = []
        for a in soup.find_all("a", href=True):
            href = a["href"]
            absolute = urljoin(base_url, href)
            if urlparse(absolute).hostname == domain:
                links.append(absolute.split("#")[0])  # strip fragments
        return links
