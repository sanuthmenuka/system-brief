"""Concrete repository implementations (Repository Pattern).

Each class implements the matching ABC from domain.ports and talks only
to SQLAlchemy via the session.  No raw SQL anywhere.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta
from typing import List, Optional

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.entities import (
    Article,
    Delivery,
    OutboxMessage,
    Source,
    Subscriber,
)
from app.domain.ports import (
    ArticleRepository,
    DeliveryRepository,
    OutboxRepository,
    SourceRepository,
    SubscriberRepository,
)
from app.domain.value_objects import ArticleStatus, Tag
from app.infrastructure.database.models import (
    ArticleModel,
    DeliveryModel,
    OutboxModel,
    SourceModel,
    SubscriberModel,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Mappers
# ---------------------------------------------------------------------------


def _article_to_entity(row: ArticleModel) -> Article:
    tags = [Tag(t) for t in json.loads(row.tags)] if row.tags else []
    return Article(
        id=row.id,
        canonical_url=row.canonical_url,
        normalized_url=row.normalized_url,
        title=row.title,
        author=row.author,
        site=row.site,
        published_date=row.published_date,
        summary=row.summary,
        tags=tags,
        content_hash=row.content_hash,
        discovered_at=row.discovered_at,
        quality_score=row.quality_score,
        status=ArticleStatus(row.status),
        pinned=row.pinned,
        score_override=row.score_override,
    )


def _source_to_entity(row: SourceModel) -> Source:
    return Source(
        id=row.id,
        name=row.name,
        url=row.url,
        source_type=row.source_type,
        domain_trust_weight=row.domain_trust_weight,
        active=row.active,
        blacklisted=row.blacklisted,
    )


def _subscriber_to_entity(row: SubscriberModel) -> Subscriber:
    return Subscriber(
        id=row.id,
        phone_number=row.phone_number,
        opted_in=row.opted_in,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _delivery_to_entity(row: DeliveryModel) -> Delivery:
    return Delivery(
        id=row.id,
        article_id=row.article_id,
        subscriber_id=row.subscriber_id,
        sent_at=row.sent_at,
        status=row.status,
        twilio_message_sid=row.twilio_message_sid,
        error_detail=row.error_detail,
    )


def _outbox_to_entity(row: OutboxModel) -> OutboxMessage:
    return OutboxMessage(
        id=row.id,
        article_id=row.article_id,
        subscriber_id=row.subscriber_id,
        message_body=row.message_body,
        idempotency_key=row.idempotency_key,
        status=row.status,
        attempts=row.attempts,
        created_at=row.created_at,
        sent_at=row.sent_at,
        error_detail=row.error_detail,
    )


# ---------------------------------------------------------------------------
# ArticleRepository
# ---------------------------------------------------------------------------


class SQLArticleRepository(ArticleRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_canonical_url(self, url: str) -> Optional[Article]:
        result = await self._session.execute(
            select(ArticleModel).where(ArticleModel.canonical_url == url)
        )
        row = result.scalar_one_or_none()
        return _article_to_entity(row) if row else None

    async def get_by_normalized_url(self, url: str) -> Optional[Article]:
        result = await self._session.execute(
            select(ArticleModel).where(ArticleModel.normalized_url == url)
        )
        row = result.scalar_one_or_none()
        return _article_to_entity(row) if row else None

    async def get_by_content_hash(self, content_hash: str) -> Optional[Article]:
        result = await self._session.execute(
            select(ArticleModel).where(ArticleModel.content_hash == content_hash)
        )
        row = result.scalar_one_or_none()
        return _article_to_entity(row) if row else None

    async def save(self, article: Article) -> Article:
        row = ArticleModel(
            canonical_url=article.canonical_url,
            normalized_url=article.normalized_url,
            title=article.title,
            author=article.author,
            site=article.site,
            published_date=article.published_date,
            summary=article.summary,
            tags=json.dumps([t.value for t in article.tags]),
            content_hash=article.content_hash,
            discovered_at=article.discovered_at,
            quality_score=article.quality_score,
            status=article.status.value,
            pinned=article.pinned,
            score_override=article.score_override,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        article.id = row.id
        return article

    async def update(self, article: Article) -> Article:
        await self._session.execute(
            update(ArticleModel)
            .where(ArticleModel.id == article.id)
            .values(
                quality_score=article.quality_score,
                status=article.status.value,
                pinned=article.pinned,
                score_override=article.score_override,
                tags=json.dumps([t.value for t in article.tags]),
            )
        )
        await self._session.commit()
        return article

    async def list_by_status(self, status: str, limit: int = 50) -> List[Article]:
        result = await self._session.execute(
            select(ArticleModel)
            .where(ArticleModel.status == status)
            .order_by(ArticleModel.quality_score.desc())
            .limit(limit)
        )
        return [_article_to_entity(row) for row in result.scalars().all()]

    async def blacklist_url(self, url: str) -> None:
        await self._session.execute(
            update(ArticleModel)
            .where(ArticleModel.canonical_url == url)
            .values(status=ArticleStatus.BLACKLISTED.value)
        )
        await self._session.commit()

    async def blacklist_domain(self, domain: str) -> None:
        await self._session.execute(
            update(ArticleModel)
            .where(ArticleModel.site == domain)
            .values(status=ArticleStatus.BLACKLISTED.value)
        )
        await self._session.commit()


# ---------------------------------------------------------------------------
# SourceRepository
# ---------------------------------------------------------------------------


class SQLSourceRepository(SourceRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_active(self) -> List[Source]:
        result = await self._session.execute(
            select(SourceModel).where(
                SourceModel.active.is_(True),
                SourceModel.blacklisted.is_(False),
            )
        )
        return [_source_to_entity(row) for row in result.scalars().all()]

    async def save(self, source: Source) -> Source:
        row = SourceModel(
            name=source.name,
            url=source.url,
            source_type=source.source_type,
            domain_trust_weight=source.domain_trust_weight,
            active=source.active,
            blacklisted=source.blacklisted,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        source.id = row.id
        return source

    async def get_by_id(self, source_id: int) -> Optional[Source]:
        result = await self._session.execute(
            select(SourceModel).where(SourceModel.id == source_id)
        )
        row = result.scalar_one_or_none()
        return _source_to_entity(row) if row else None


# ---------------------------------------------------------------------------
# SubscriberRepository
# ---------------------------------------------------------------------------


class SQLSubscriberRepository(SubscriberRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_opted_in(self) -> List[Subscriber]:
        result = await self._session.execute(
            select(SubscriberModel).where(SubscriberModel.opted_in.is_(True))
        )
        return [_subscriber_to_entity(row) for row in result.scalars().all()]

    async def get_by_phone(self, phone: str) -> Optional[Subscriber]:
        result = await self._session.execute(
            select(SubscriberModel).where(SubscriberModel.phone_number == phone)
        )
        row = result.scalar_one_or_none()
        return _subscriber_to_entity(row) if row else None

    async def get_by_phone_id(self, subscriber_id: int) -> Optional[Subscriber]:
        result = await self._session.execute(
            select(SubscriberModel).where(SubscriberModel.id == subscriber_id)
        )
        row = result.scalar_one_or_none()
        return _subscriber_to_entity(row) if row else None

    async def save(self, subscriber: Subscriber) -> Subscriber:
        row = SubscriberModel(
            phone_number=subscriber.phone_number,
            opted_in=subscriber.opted_in,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        subscriber.id = row.id
        return subscriber

    async def update(self, subscriber: Subscriber) -> Subscriber:
        await self._session.execute(
            update(SubscriberModel)
            .where(SubscriberModel.id == subscriber.id)
            .values(opted_in=subscriber.opted_in)
        )
        await self._session.commit()
        return subscriber


# ---------------------------------------------------------------------------
# DeliveryRepository
# ---------------------------------------------------------------------------


class SQLDeliveryRepository(DeliveryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, delivery: Delivery) -> Delivery:
        row = DeliveryModel(
            article_id=delivery.article_id,
            subscriber_id=delivery.subscriber_id,
            sent_at=delivery.sent_at,
            status=delivery.status,
            twilio_message_sid=delivery.twilio_message_sid,
            error_detail=delivery.error_detail,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        delivery.id = row.id
        return delivery

    async def get_by_subscriber(self, subscriber_id: int, limit: int = 30) -> List[Delivery]:
        result = await self._session.execute(
            select(DeliveryModel)
            .where(DeliveryModel.subscriber_id == subscriber_id)
            .order_by(DeliveryModel.sent_at.desc())
            .limit(limit)
        )
        return [_delivery_to_entity(row) for row in result.scalars().all()]

    async def get_recently_sent_article_ids(self, days: int = 7) -> List[int]:
        cutoff = datetime.utcnow() - timedelta(days=days)
        result = await self._session.execute(
            select(DeliveryModel.article_id)
            .where(
                DeliveryModel.status == "delivered",
                DeliveryModel.sent_at >= cutoff,
            )
            .distinct()
        )
        return [row[0] for row in result.all()]


# ---------------------------------------------------------------------------
# OutboxRepository
# ---------------------------------------------------------------------------


class SQLOutboxRepository(OutboxRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def save(self, message: OutboxMessage) -> OutboxMessage:
        row = OutboxModel(
            article_id=message.article_id,
            subscriber_id=message.subscriber_id,
            message_body=message.message_body,
            idempotency_key=message.idempotency_key,
            status=message.status,
        )
        self._session.add(row)
        await self._session.commit()
        await self._session.refresh(row)
        message.id = row.id
        return message

    async def get_pending(self, limit: int = 100) -> List[OutboxMessage]:
        result = await self._session.execute(
            select(OutboxModel)
            .where(OutboxModel.status == "pending")
            .order_by(OutboxModel.created_at.asc())
            .limit(limit)
        )
        return [_outbox_to_entity(row) for row in result.scalars().all()]

    async def mark_sent(self, message_id: int, twilio_sid: str) -> None:
        await self._session.execute(
            update(OutboxModel)
            .where(OutboxModel.id == message_id)
            .values(status="sent", sent_at=datetime.utcnow(), error_detail=None)
        )
        await self._session.commit()

    async def mark_failed(self, message_id: int, error: str, increment_attempts: bool = True) -> None:
        stmt = (
            update(OutboxModel)
            .where(OutboxModel.id == message_id)
            .values(status="failed", error_detail=error)
        )
        if increment_attempts:
            stmt = stmt.values(attempts=OutboxModel.attempts + 1)
        await self._session.execute(stmt)
        await self._session.commit()

    async def exists_by_idempotency_key(self, key: str) -> bool:
        result = await self._session.execute(
            select(OutboxModel.id).where(OutboxModel.idempotency_key == key).limit(1)
        )
        return result.scalar_one_or_none() is not None
