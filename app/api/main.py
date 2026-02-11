"""FastAPI application factory.

Responsibilities:
  - Create the FastAPI instance and mount routers.
  - Start/stop the APScheduler background scheduler on lifespan events.
  - Expose a /health endpoint for container liveness probes.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from sqlalchemy import select

from app.api.routes import articles as articles_router
from app.api.routes import subscribers as subscribers_router
from app.config import settings
from app.infrastructure.database.models import SourceModel
from app.infrastructure.database.session import AsyncSessionLocal
from app.infrastructure.scheduler.jobs import register_jobs, scheduler

logging.basicConfig(level=getattr(logging, settings.log_level.upper(), logging.INFO))
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lifespan (startup + shutdown)
# ---------------------------------------------------------------------------


async def seed_sources() -> None:
    """Insert Source rows from env config if they don't already exist.

    RSS_FEED_URLS  → source_type="rss"
    SCRAPE_URLS    → source_type="crawl"

    Idempotent: rows with a matching url are left untouched.
    """
    pairs: list[tuple[str, str]] = []
    for url in (settings.rss_feed_urls or "").split(","):
        url = url.strip()
        if url:
            pairs.append((url, "rss"))
    for url in (settings.scrape_urls or "").split(","):
        url = url.strip()
        if url:
            pairs.append((url, "crawl"))

    if not pairs:
        logger.info("seed_sources: no URLs configured — nothing to seed.")
        return

    async with AsyncSessionLocal() as session:
        for url, source_type in pairs:
            result = await session.execute(
                select(SourceModel.id).where(SourceModel.url == url)
            )
            if result.scalar_one_or_none() is not None:
                continue  # already seeded
            name = url.split("://", 1)[-1].split("/")[0]  # e.g. "highscalability.com"
            session.add(SourceModel(
                name=name,
                url=url,
                source_type=source_type,
                domain_trust_weight=1.0,
                active=True,
                blacklisted=False,
            ))
        await session.commit()

    logger.info("seed_sources: seeded %d source(s).", len(pairs))


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    logger.info("Starting up — seeding sources…")
    await seed_sources()
    logger.info("Registering scheduler jobs…")
    register_jobs()
    yield
    logger.info("Shutting down — stopping scheduler…")
    scheduler.shutdown(wait=False)


# ---------------------------------------------------------------------------
# App instance
# ---------------------------------------------------------------------------

app = FastAPI(
    title="CS Article Digest",
    description="Discover, score, and deliver curated system-design articles via WhatsApp.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(articles_router.router)
app.include_router(subscribers_router.router)


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}
