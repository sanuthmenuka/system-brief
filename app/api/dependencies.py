"""Dependency injection wiring.

Each async factory returns a fully-wired use-case instance.
FastAPI routes (and the scheduler jobs) call these to get their dependencies.
"""

from __future__ import annotations

from app.application.discover_articles import DiscoverArticles
from app.application.export_articles import ExportArticles
from app.application.score_articles import ScoreArticles
from app.application.select_daily_digest import SelectDailyDigest
from app.application.send_digest import SendDigest
from app.config import settings
from app.infrastructure.acquisition.rss_acquirer import RSSAcquirer
from app.infrastructure.acquisition.scraper_acquirer import ScraperAcquirer
from app.infrastructure.acquisition.tavily_acquirer import TavilyAcquirer
from app.infrastructure.database.session import AsyncSessionLocal
from app.infrastructure.database.repositories import (
    SQLArticleRepository,
    SQLDeliveryRepository,
    SQLOutboxRepository,
    SQLSourceRepository,
    SQLSubscriberRepository,
)
from app.infrastructure.scoring.default_scorer import DefaultScoringPolicy
from app.infrastructure.whatsapp.factory import create_whatsapp_provider


# ---------------------------------------------------------------------------
# Use-case factories
# ---------------------------------------------------------------------------


async def get_discover_articles() -> DiscoverArticles:
    async with AsyncSessionLocal() as session:
        # Parse Tavily search queries from comma-separated string
        tavily_queries = [
            q.strip() for q in settings.tavily_search_queries.split(",")
            if q.strip()
        ]

        # Only create Tavily acquirer if API key is configured
        tavily_acquirer = None
        if settings.tavily_api_key and tavily_queries:
            tavily_acquirer = TavilyAcquirer(
                api_key=settings.tavily_api_key,
                search_queries=tavily_queries,
                max_results=settings.tavily_max_results,
                search_depth=settings.tavily_search_depth,
            )

        return DiscoverArticles(
            source_repo=SQLSourceRepository(session),
            article_repo=SQLArticleRepository(session),
            rss_acquirer=RSSAcquirer(),
            scraper_acquirer=ScraperAcquirer(),
            tavily_acquirer=tavily_acquirer,
        )


async def get_score_articles() -> ScoreArticles:
    async with AsyncSessionLocal() as session:
        return ScoreArticles(
            article_repo=SQLArticleRepository(session),
            delivery_repo=SQLDeliveryRepository(session),
            scoring_policy=DefaultScoringPolicy(),
        )


async def get_select_daily_digest() -> SelectDailyDigest:
    async with AsyncSessionLocal() as session:
        return SelectDailyDigest(
            article_repo=SQLArticleRepository(session),
            delivery_repo=SQLDeliveryRepository(session),
        )


async def get_send_digest() -> SendDigest:
    async with AsyncSessionLocal() as session:
        return SendDigest(
            select_digest=SelectDailyDigest(
                article_repo=SQLArticleRepository(session),
                delivery_repo=SQLDeliveryRepository(session),
            ),
            subscriber_repo=SQLSubscriberRepository(session),
            outbox_repo=SQLOutboxRepository(session),
            delivery_repo=SQLDeliveryRepository(session),
            whatsapp=create_whatsapp_provider(),
        )


async def get_export_articles() -> ExportArticles:
    async with AsyncSessionLocal() as session:
        return ExportArticles(
            article_repo=SQLArticleRepository(session),
            exports_dir=settings.exports_dir,
        )


# ---------------------------------------------------------------------------
# Raw repo factories (used directly by admin routes)
# ---------------------------------------------------------------------------


async def get_article_repo() -> SQLArticleRepository:
    async with AsyncSessionLocal() as session:
        return SQLArticleRepository(session)


async def get_subscriber_repo() -> SQLSubscriberRepository:
    async with AsyncSessionLocal() as session:
        return SQLSubscriberRepository(session)


async def get_delivery_repo() -> SQLDeliveryRepository:
    async with AsyncSessionLocal() as session:
        return SQLDeliveryRepository(session)
