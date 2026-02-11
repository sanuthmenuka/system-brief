"""SQLAlchemy ORM models — map 1:1 to domain entities."""

from __future__ import annotations

import json

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass


class ArticleModel(Base):
    __tablename__ = "articles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    canonical_url = Column(String(2048), unique=True, nullable=False, index=True)
    normalized_url = Column(String(2048), unique=True, nullable=False, index=True)
    title = Column(String(512), nullable=False)
    author = Column(String(256), nullable=True)
    site = Column(String(256), nullable=False, index=True)
    published_date = Column(DateTime, nullable=True)
    summary = Column(Text, nullable=False)
    # JSON array of Tag enum values stored as text
    tags = Column(Text, nullable=False, default="[]")
    content_hash = Column(String(64), unique=True, nullable=False, index=True)
    discovered_at = Column(DateTime, server_default=func.now(), nullable=False)
    quality_score = Column(Float, nullable=False, default=0.0)
    status = Column(String(32), nullable=False, default="new", index=True)
    pinned = Column(Boolean, nullable=False, default=False)
    score_override = Column(Float, nullable=True)

    # -- helpers ---------------------------------------------------------------

    @property
    def tags_list(self) -> list[str]:
        return json.loads(self.tags)

    @tags_list.setter
    def tags_list(self, value: list[str]) -> None:
        self.tags = json.dumps(value)


class SourceModel(Base):
    __tablename__ = "sources"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(256), nullable=False)
    url = Column(String(2048), unique=True, nullable=False)
    source_type = Column(String(32), nullable=False)   # "rss" | "crawl"
    domain_trust_weight = Column(Float, nullable=False, default=1.0)
    active = Column(Boolean, nullable=False, default=True)
    blacklisted = Column(Boolean, nullable=False, default=False)


class SubscriberModel(Base):
    __tablename__ = "subscribers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    phone_number = Column(String(32), unique=True, nullable=False, index=True)
    opted_in = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)


class DeliveryModel(Base):
    __tablename__ = "deliveries"

    id = Column(Integer, primary_key=True, autoincrement=True)
    article_id = Column(Integer, nullable=False, index=True)
    subscriber_id = Column(Integer, nullable=False, index=True)
    sent_at = Column(DateTime, nullable=True)
    status = Column(String(32), nullable=False, default="pending")
    twilio_message_sid = Column(String(256), nullable=True)
    error_detail = Column(Text, nullable=True)


class OutboxModel(Base):
    __tablename__ = "outbox"

    id = Column(Integer, primary_key=True, autoincrement=True)
    article_id = Column(Integer, nullable=False, index=True)
    subscriber_id = Column(Integer, nullable=False, index=True)
    message_body = Column(Text, nullable=False)
    idempotency_key = Column(String(256), unique=True, nullable=False, index=True)
    status = Column(String(32), nullable=False, default="pending", index=True)
    attempts = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)
    sent_at = Column(DateTime, nullable=True)
    error_detail = Column(Text, nullable=True)
