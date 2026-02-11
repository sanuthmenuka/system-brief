"""Use case: ScoreArticles

Runs the pluggable ScoringPolicy against every NEW article and
persists the resulting quality_score.
"""

from __future__ import annotations

import logging
from typing import List

from app.domain.entities import Article
from app.domain.ports import ArticleRepository, DeliveryRepository, ScoringPolicy
from app.domain.value_objects import ArticleStatus

logger = logging.getLogger(__name__)


class ScoreArticles:
    def __init__(
        self,
        article_repo: ArticleRepository,
        delivery_repo: DeliveryRepository,
        scoring_policy: ScoringPolicy,   # Strategy — injected
    ) -> None:
        self._article_repo = article_repo
        self._delivery_repo = delivery_repo
        self._scoring_policy = scoring_policy

    async def execute(self) -> List[Article]:
        """Score all NEW articles.  Returns the updated article list."""
        new_articles = await self._article_repo.list_by_status(ArticleStatus.NEW)
        recently_sent_ids = await self._delivery_repo.get_recently_sent_article_ids(days=30)

        scored: List[Article] = []
        for article in new_articles:
            # Manual score override takes precedence
            if article.score_override is not None:
                article.quality_score = article.score_override
                logger.info("Article id=%s: using manual score_override=%.2f", article.id, article.quality_score)
            else:
                article.quality_score = await self._scoring_policy.score(article, recently_sent_ids)
                logger.info("Article id=%s: scored %.2f", article.id, article.quality_score)

            await self._article_repo.update(article)
            scored.append(article)

        logger.info("Scored %d articles.", len(scored))
        return scored
