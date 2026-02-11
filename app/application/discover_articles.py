"""Use case: DiscoverArticles

Orchestrates content acquisition across all active sources,
deduplicates against the database, and persists genuinely-new articles.
"""

from __future__ import annotations

import logging
from typing import List, Optional

from app.domain.entities import Article, Source
from app.domain.ports import ArticleRepository, ContentAcquirer, SourceRepository
from app.domain.value_objects import ArticleStatus

logger = logging.getLogger(__name__)


class DiscoverArticles:
    """Application-level use case — no infrastructure knowledge required."""

    def __init__(
        self,
        source_repo: SourceRepository,
        article_repo: ArticleRepository,
        rss_acquirer: ContentAcquirer,      # Strategy A
        scraper_acquirer: ContentAcquirer,   # Strategy B
        tavily_acquirer: Optional[ContentAcquirer] = None,  # Strategy C (optional)
    ) -> None:
        self._source_repo = source_repo
        self._article_repo = article_repo
        self._acquirers = {
            "rss": rss_acquirer,
            "crawl": scraper_acquirer,
        }
        self._tavily_acquirer = tavily_acquirer

    async def execute(self) -> List[Article]:
        """Run discovery across all active sources.  Returns list of persisted new articles."""
        sources = await self._source_repo.list_active()

        # Group sources by type for the appropriate acquirer strategy
        sources_by_type: dict[str, List[Source]] = {}
        for src in sources:
            sources_by_type.setdefault(src.source_type, []).append(src)

        new_articles: List[Article] = []

        # Run source-based acquirers (RSS, scraper)
        for src_type, src_list in sources_by_type.items():
            acquirer = self._acquirers.get(src_type)
            if acquirer is None:
                logger.warning("No acquirer registered for source_type=%s — skipping.", src_type)
                continue

            candidates = await acquirer.acquire(src_list)
            logger.info("Acquirer '%s' returned %d candidates.", src_type, len(candidates))

            for article in candidates:
                persisted = await self._dedupe_and_persist(article)
                if persisted:
                    new_articles.append(persisted)

        # Run Tavily acquirer if configured (not tied to sources)
        if self._tavily_acquirer:
            try:
                candidates = await self._tavily_acquirer.acquire([])  # Empty sources list
                logger.info("Tavily acquirer returned %d candidates.", len(candidates))

                for article in candidates:
                    persisted = await self._dedupe_and_persist(article)
                    if persisted:
                        new_articles.append(persisted)
            except Exception as exc:  # noqa: BLE001
                logger.error("Tavily acquisition failed: %s", exc)

        logger.info("Discovery complete. %d new articles persisted.", len(new_articles))
        return new_articles

    # -- private ---------------------------------------------------------------

    async def _dedupe_and_persist(self, article: Article) -> Article | None:
        """Check deduplication (canonical → normalized → hash).  Persist if new."""

        # 1) canonical URL
        if await self._article_repo.get_by_canonical_url(article.canonical_url):
            logger.debug("Duplicate (canonical): %s", article.canonical_url)
            return None

        # 2) normalized URL
        if await self._article_repo.get_by_normalized_url(article.normalized_url):
            logger.debug("Duplicate (normalized): %s", article.normalized_url)
            return None

        # 3) content hash
        if article.content_hash and await self._article_repo.get_by_content_hash(article.content_hash):
            logger.debug("Duplicate (content_hash): %s", article.content_hash)
            return None

        article.status = ArticleStatus.NEW
        saved = await self._article_repo.save(article)
        logger.info("Persisted new article id=%s: %s", saved.id, saved.title)
        return saved
