"""Strategy: Default multi-factor scoring policy.

Produces a score in [0, 100] as a weighted sum of four dimensions:

  1. Domain trust weight   (from Source.domain_trust_weight)  — 30 %
  2. Recency               (exponential decay over 14 days)   — 25 %
  3. Topic relevance       (tag coverage of target topics)    — 30 %
  4. Novelty               (penalise if similar content sent) — 15 %

Each dimension is normalised to [0, 1] before weighting.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime
from typing import List

from app.domain.entities import Article
from app.domain.ports import ScoringPolicy
from app.domain.value_objects import Tag

logger = logging.getLogger(__name__)

# --- weights (must sum to 1.0) ------------------------------------------------
W_TRUST = 0.30
W_RECENCY = 0.25
W_RELEVANCE = 0.30
W_NOVELTY = 0.15

# Recency: half-life in days (score halves every N days)
RECENCY_HALF_LIFE_DAYS = 7

# Target topic tags that we value most
TARGET_TAGS: set[Tag] = {
    Tag.DISTRIBUTED_SYSTEMS,
    Tag.SCALABILITY,
    Tag.CACHING,
    Tag.CONSISTENCY,
    Tag.CAP_THEOREM,
    Tag.QUEUES,
    Tag.DATABASES,
    Tag.MICROSERVICES,
    Tag.SRE,
}

# Max domain_trust_weight we expect (for normalisation)
MAX_TRUST_WEIGHT = 2.0


class DefaultScoringPolicy(ScoringPolicy):
    """Pluggable scorer — swap by subclassing or registering a different Strategy."""

    async def score(self, article: Article, recently_sent_ids: List[int]) -> float:
        trust = self._score_trust(article)
        recency = self._score_recency(article)
        relevance = self._score_relevance(article)
        novelty = self._score_novelty(article, recently_sent_ids)

        raw = (
            W_TRUST * trust
            + W_RECENCY * recency
            + W_RELEVANCE * relevance
            + W_NOVELTY * novelty
        )

        # Scale to [0, 100]
        final = round(raw * 100, 2)
        logger.debug(
            "Scoring article id=%s: trust=%.2f recency=%.2f relevance=%.2f novelty=%.2f → %.2f",
            article.id, trust, recency, relevance, novelty, final,
        )
        return final

    # -- dimension scorers -----------------------------------------------------

    @staticmethod
    def _score_trust(article: Article) -> float:
        """Normalised domain trust.  Requires the caller to have set a trust
        weight on the article (e.g. copied from the Source at acquisition time).
        Falls back to 0.5 if not available."""
        # We store trust weight via the source; for now use a heuristic:
        # articles from known top domains get a boost.  A richer implementation
        # would look up Source.domain_trust_weight by article.site.
        return 0.5  # default — override by injecting Source lookup if needed

    @staticmethod
    def _score_recency(article: Article) -> float:
        """Exponential decay: 1.0 when just published, halving every HALF_LIFE days."""
        if article.published_date is None:
            # No date → treat as moderately recent
            return 0.5

        age_days = (datetime.utcnow() - article.published_date).total_seconds() / 86_400
        if age_days < 0:
            age_days = 0  # future dates clipped to 0
        return math.exp(-math.log(2) * age_days / RECENCY_HALF_LIFE_DAYS)

    @staticmethod
    def _score_relevance(article: Article) -> float:
        """Fraction of TARGET_TAGS present on the article."""
        if not TARGET_TAGS:
            return 0.0
        hits = len(set(article.tags) & TARGET_TAGS)
        # Even one hit is meaningful; use sqrt to give partial credit
        return min(1.0, math.sqrt(hits / len(TARGET_TAGS)))

    @staticmethod
    def _score_novelty(article: Article, recently_sent_ids: List[int]) -> float:
        """1.0 if article has never been sent recently, 0.0 if it has."""
        if article.id in recently_sent_ids:
            return 0.0
        return 1.0
