"""Strategy: Tavily-based content acquisition.

Uses Tavily's research API to discover research papers and technical blog posts.
Converts search results into Article entities with auto-tagging.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime
from typing import List
from urllib.parse import urlparse

import httpx
from tavily import TavilyClient

from app.domain.entities import Article, Source
from app.domain.ports import ContentAcquirer
from app.domain.value_objects import ContentHash, NormalizedURL, Tag

logger = logging.getLogger(__name__)

# Seconds between Tavily API requests (rate limiting)
RATE_LIMIT_INTERVAL = 1.0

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
    """Auto-tag based on keywords in the text."""
    lower = text.lower()
    return list({tag for kw, tag in _KEYWORD_TAG_MAP.items() if kw in lower})


class TavilyAcquirer(ContentAcquirer):
    """Acquires articles from Tavily research searches."""

    def __init__(
        self,
        api_key: str,
        search_queries: List[str],
        max_results: int = 10,
        search_depth: str = "advanced",
    ) -> None:
        """Initialize Tavily acquirer.

        Args:
            api_key: Tavily API key
            search_queries: List of search queries to execute
            max_results: Maximum results per query
            search_depth: "basic" or "advanced" (advanced provides more detailed results)
        """
        if not api_key:
            raise ValueError("Tavily API key is required")

        self.client = TavilyClient(api_key=api_key)
        self.search_queries = search_queries
        self.max_results = max_results
        self.search_depth = search_depth

    async def acquire(self, sources: List[Source]) -> List[Article]:
        """Execute Tavily searches and convert results to Articles.

        Note: Tavily searches are not tied to specific sources like RSS/scraping.
        The sources parameter is ignored for Tavily searches.
        """
        articles: List[Article] = []

        for query in self.search_queries:
            query = query.strip()
            if not query:
                continue

            try:
                # Rate limiting between queries
                await asyncio.sleep(RATE_LIMIT_INTERVAL)

                # Execute Tavily search
                results = await self._search_tavily(query)
                articles.extend(results)

                logger.info(
                    "Tavily search '%s': found %d results",
                    query[:50],
                    len(results)
                )
            except Exception as exc:  # noqa: BLE001
                logger.error("Tavily search failed for query '%s': %s", query[:50], exc)

        # Deduplicate by URL (Tavily might return same result for different queries)
        seen_urls = set()
        unique_articles = []
        for article in articles:
            if article.canonical_url not in seen_urls:
                seen_urls.add(article.canonical_url)
                unique_articles.append(article)

        logger.info(
            "Tavily acquisition complete: %d total results, %d unique articles",
            len(articles),
            len(unique_articles)
        )
        return unique_articles

    # -- private ---------------------------------------------------------------

    async def _search_tavily(self, query: str) -> List[Article]:
        """Execute a single Tavily search and convert results to Articles."""
        try:
            # Tavily client is synchronous, run in executor to avoid blocking
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.client.search(
                    query=query,
                    max_results=self.max_results,
                    search_depth=self.search_depth,
                    include_raw_content=False,  # Don't need full HTML
                )
            )
        except Exception as exc:
            logger.error("Tavily API error for query '%s': %s", query, exc)
            raise

        articles: List[Article] = []
        results = response.get("results", [])

        for result in results:
            try:
                article = await self._result_to_article(result, query)
                if article:
                    articles.append(article)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Failed to convert Tavily result to article: %s (URL: %s)",
                    exc,
                    result.get("url", "unknown")
                )

        return articles

    async def _result_to_article(self, result: dict, query: str) -> Article | None:
        """Convert a Tavily search result to an Article entity."""
        url = result.get("url")
        if not url:
            return None

        title = result.get("title", "")
        content = result.get("content", "")  # Summary/snippet from Tavily

        # Tavily sometimes includes score
        score = result.get("score")

        # Extract domain as site name
        parsed = urlparse(url)
        site = parsed.hostname or "tavily"

        # Auto-tag based on content and title
        tag_source = f"{title} {content} {query}"
        tags = _auto_tag(tag_source)

        # Normalize URL and compute content hash
        normalized = NormalizedURL(url).value
        content_hash = ContentHash(content or title).value

        # Tavily doesn't provide published date, use current time as fallback
        # This will be less useful for recency scoring, but acceptable for discovery
        published_date = datetime.utcnow()

        return Article(
            id=None,
            canonical_url=url,
            normalized_url=normalized,
            title=title,
            author=None,  # Tavily doesn't provide author
            site=site,
            published_date=published_date,
            summary=content[:500],  # Cap length like RSS acquirer
            tags=tags,
            content_hash=content_hash,
        )
