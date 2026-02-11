"""APScheduler job definitions.

Two jobs run on a daily cron schedule:
  1. run_discovery  — fetches + scores new articles.
  2. run_send       — selects digest + drains outbox → WhatsApp.

Both jobs are registered in app.api.main on FastAPI startup.
"""

from __future__ import annotations

import asyncio
import logging

from apscheduler.schedulers.background import BackgroundScheduler  # type: ignore[import-untyped]

from app.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Scheduler instance (singleton, created once)
# ---------------------------------------------------------------------------

scheduler = BackgroundScheduler(timezone=settings.schedule_timezone)


# ---------------------------------------------------------------------------
# Job functions (sync wrappers around async use cases)
# ---------------------------------------------------------------------------


def run_discovery() -> None:
    """Discover new articles + score them."""
    logger.info("[scheduler] run_discovery started")
    asyncio.run(_async_discovery())


def run_send() -> None:
    """Select daily digest and send via WhatsApp."""
    logger.info("[scheduler] run_send started")
    asyncio.run(_async_send())


# ---------------------------------------------------------------------------
# Async implementations (import use cases lazily to avoid circular imports)
# ---------------------------------------------------------------------------


async def _async_discovery() -> None:
    from app.api.dependencies import get_discover_articles, get_score_articles, get_export_articles

    discover = await get_discover_articles()
    score = await get_score_articles()
    export = await get_export_articles()

    # Execute discovery and scoring
    new_articles = await discover.execute()
    await score.execute()

    # Optionally export discovered articles to JSON and CSV
    if new_articles:
        try:
            await export.export_to_json(status="new", limit=100)
            await export.export_to_csv(status="new", limit=100)
            logger.info("[scheduler] Exported %d new articles", len(new_articles))
        except Exception as exc:  # noqa: BLE001
            logger.error("[scheduler] Export failed: %s", exc)

    logger.info("[scheduler] run_discovery complete")


async def _async_send() -> None:
    from app.api.dependencies import get_send_digest

    send = await get_send_digest()
    await send.execute()
    logger.info("[scheduler] run_send complete")


# ---------------------------------------------------------------------------
# Registration helper (called from FastAPI startup)
# ---------------------------------------------------------------------------


def register_jobs() -> None:
    """Add cron jobs and start the scheduler.

    Discovery runs first (DISCOVERY_CRON), then send (SEND_CRON).
    Both are configurable via .env.
    """
    scheduler.add_job(
        run_discovery,
        trigger="cron",
        id="daily_discovery",
        # Default: 06:00 — overridden by settings.discovery_cron
        hour=settings.discovery_hour,
        minute=settings.discovery_minute,
        replace_existing=True,
    )
    scheduler.add_job(
        run_send,
        trigger="cron",
        id="daily_send",
        # Default: 09:00 — overridden by settings.send_hour / send_minute
        hour=settings.send_hour,
        minute=settings.send_minute,
        replace_existing=True,
    )
    scheduler.start()
    logger.info(
        "[scheduler] Jobs registered. Discovery=%02d:%02d, Send=%02d:%02d (%s)",
        settings.discovery_hour, settings.discovery_minute,
        settings.send_hour, settings.send_minute,
        settings.schedule_timezone,
    )
