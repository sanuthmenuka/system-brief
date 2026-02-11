"""Use case: SelectDailyDigest

Selects exactly 2 articles for today's digest.

Selection rules (in order of priority):
  1. Pinned articles that haven't been sent in the last N days.
  2. Highest quality_score among NEW articles not sent recently.
  3. Never pick blacklisted articles.
"""

from __future__ import annotations

import logging
from typing import List

from app.domain.entities import Article
from app.domain.ports import ArticleRepository, DeliveryRepository
from app.domain.value_objects import ArticleStatus

logger = logging.getLogger(__name__)

DIGEST_SIZE = 2
RECENT_WINDOW_DAYS = 7  # an article sent within this window is excluded


class SelectDailyDigest:
    def __init__(
        self,
        article_repo: ArticleRepository,
        delivery_repo: DeliveryRepository,
    ) -> None:
        self._article_repo = article_repo
        self._delivery_repo = delivery_repo

    async def execute(self) -> List[Article]:
        """Return exactly DIGEST_SIZE articles, or fewer if not enough candidates."""
        recently_sent_ids = await self._delivery_repo.get_recently_sent_article_ids(days=RECENT_WINDOW_DAYS)

        # Fetch all NEW articles (excludes blacklisted/archived at repo level)
        candidates = await self._article_repo.list_by_status(ArticleStatus.NEW)

        # Filter out recently sent
        candidates = [a for a in candidates if a.id not in recently_sent_ids]

        if not candidates:
            logger.warning("No eligible articles for today's digest.")
            return []

        # Partition: pinned first, then by score descending
        pinned = sorted([a for a in candidates if a.pinned], key=lambda a: a.quality_score, reverse=True)
        unpinned = sorted([a for a in candidates if not a.pinned], key=lambda a: a.quality_score, reverse=True)

        # Build digest: fill from pinned first, then unpinned
        digest: List[Article] = []
        for pool in (pinned, unpinned):
            for article in pool:
                if len(digest) >= DIGEST_SIZE:
                    break
                digest.append(article)
            if len(digest) >= DIGEST_SIZE:
                break

        logger.info("Selected %d articles for digest: %s", len(digest), [a.id for a in digest])
        return digest
