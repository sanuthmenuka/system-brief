"""Use case: SendDigest

Implements the Outbox Pattern for reliable, idempotent delivery:
  1. SelectDailyDigest picks the 2 articles.
  2. For each (article, subscriber) pair an OutboxMessage is written.
  3. A drain loop reads pending outbox rows, sends via WhatsAppProvider,
     and transitions each row to "sent" or "failed".
  4. A Delivery record is created for audit / history.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import List

from app.domain.entities import Article, Delivery, OutboxMessage, Subscriber
from app.domain.ports import (
    DeliveryRepository,
    OutboxRepository,
    SubscriberRepository,
    WhatsAppProvider,
)
from app.application.select_daily_digest import SelectDailyDigest

logger = logging.getLogger(__name__)

MAX_RETRIES = 3


def _build_message(article: Article) -> str:
    """Format the WhatsApp message body per spec."""
    return (
        f"*{article.title}*\n\n"
        f"{article.summary}\n\n"
        f"{article.canonical_url}"
    )


def _idempotency_key(article_id: int, subscriber_id: int) -> str:
    """Deterministic key: article + subscriber + calendar date."""
    return f"{article_id}:{subscriber_id}:{date.today().isoformat()}"


class SendDigest:
    def __init__(
        self,
        select_digest: SelectDailyDigest,
        subscriber_repo: SubscriberRepository,
        outbox_repo: OutboxRepository,
        delivery_repo: DeliveryRepository,
        whatsapp: WhatsAppProvider,      # Adapter — Twilio or Meta
    ) -> None:
        self._select_digest = select_digest
        self._subscriber_repo = subscriber_repo
        self._outbox_repo = outbox_repo
        self._delivery_repo = delivery_repo
        self._whatsapp = whatsapp

    async def execute(self) -> None:
        """Full send flow: select → stage outbox → drain outbox."""
        articles = await self._select_digest.execute()
        if not articles:
            logger.info("Nothing to send today.")
            return

        subscribers = await self._subscriber_repo.list_opted_in()
        if not subscribers:
            logger.warning("No opted-in subscribers.")
            return

        # --- Stage outbox (idempotent: skip if key already exists) ---
        await self._stage_outbox(articles, subscribers)

        # --- Drain outbox ---
        await self._drain_outbox()

    # -- staging ---------------------------------------------------------------

    async def _stage_outbox(self, articles: List[Article], subscribers: List[Subscriber]) -> None:
        for article in articles:
            body = _build_message(article)
            for sub in subscribers:
                key = _idempotency_key(article.id, sub.id)
                if await self._outbox_repo.exists_by_idempotency_key(key):
                    logger.debug("Outbox row already staged for key=%s — skip.", key)
                    continue

                msg = OutboxMessage(
                    id=None,
                    article_id=article.id,
                    subscriber_id=sub.id,
                    message_body=body,
                    idempotency_key=key,
                )
                await self._outbox_repo.save(msg)
                logger.info("Staged outbox message: %s", key)

    # -- draining --------------------------------------------------------------

    async def _drain_outbox(self) -> None:
        pending = await self._outbox_repo.get_pending()
        logger.info("Draining %d pending outbox messages.", len(pending))

        for msg in pending:
            await self._send_one(msg)

    async def _send_one(self, msg: OutboxMessage) -> None:
        subscriber = await self._subscriber_repo.get_by_phone_id(msg.subscriber_id)
        if subscriber is None:
            logger.error("Subscriber id=%d not found for outbox msg id=%d", msg.subscriber_id, msg.id)
            await self._outbox_repo.mark_failed(msg.id, "subscriber_not_found")
            return

        for attempt in range(1, MAX_RETRIES + 1):
            try:
                twilio_sid = await self._whatsapp.send_message(
                    to_phone=subscriber.phone_number,
                    body=msg.message_body,
                    idempotency_key=msg.idempotency_key,
                )
                # Success
                await self._outbox_repo.mark_sent(msg.id, twilio_sid)
                await self._delivery_repo.save(Delivery(
                    id=None,
                    article_id=msg.article_id,
                    subscriber_id=msg.subscriber_id,
                    sent_at=datetime.utcnow(),
                    status="delivered",
                    twilio_message_sid=twilio_sid,
                ))
                logger.info("Delivered outbox msg id=%d (twilio_sid=%s)", msg.id, twilio_sid)
                return

            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Send attempt %d/%d failed for outbox msg id=%d: %s",
                    attempt, MAX_RETRIES, msg.id, exc,
                )
                if attempt == MAX_RETRIES:
                    await self._outbox_repo.mark_failed(msg.id, str(exc))
                    await self._delivery_repo.save(Delivery(
                        id=None,
                        article_id=msg.article_id,
                        subscriber_id=msg.subscriber_id,
                        status="failed",
                        error_detail=str(exc),
                    ))
                    logger.error("Exhausted retries for outbox msg id=%d", msg.id)
