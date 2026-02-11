"""Core domain entities — plain data, no infrastructure dependencies."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional

from app.domain.value_objects import ArticleStatus, Tag


@dataclass
class Article:
    """Central aggregate — represents a discovered CS article."""

    id: Optional[int]
    canonical_url: str
    normalized_url: str
    title: str
    author: Optional[str]
    site: str                          # domain / source name
    published_date: Optional[datetime]
    summary: str                       # 1-2 sentence description
    tags: List[Tag] = field(default_factory=list)
    content_hash: str = ""             # hex SHA-256
    discovered_at: datetime = field(default_factory=datetime.utcnow)
    quality_score: float = 0.0
    status: ArticleStatus = ArticleStatus.NEW
    pinned: bool = False               # manual override: always eligible
    score_override: Optional[float] = None  # manual score adjustment


@dataclass
class Source:
    """A trusted content source (RSS feed or crawlable domain)."""

    id: Optional[int]
    name: str
    url: str                           # feed URL or base domain URL
    source_type: str                   # "rss" | "crawl"
    domain_trust_weight: float = 1.0   # multiplier in scoring
    active: bool = True
    blacklisted: bool = False


@dataclass
class Subscriber:
    """An individual WhatsApp subscriber."""

    id: Optional[int]
    phone_number: str                  # E.164 format, e.g. "+15551234567"
    opted_in: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class Delivery:
    """Record of a single message sent to a single subscriber."""

    id: Optional[int]
    article_id: int
    subscriber_id: int
    sent_at: Optional[datetime] = None
    status: str = "pending"            # "pending" | "delivered" | "failed"
    twilio_message_sid: Optional[str] = None
    error_detail: Optional[str] = None


@dataclass
class OutboxMessage:
    """Outbox-pattern staging row — guarantees at-least-once delivery."""

    id: Optional[int]
    article_id: int
    subscriber_id: int
    message_body: str
    idempotency_key: str               # "{article_id}:{subscriber_id}:{date}"
    status: str = "pending"            # "pending" | "sent" | "failed"
    attempts: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)
    sent_at: Optional[datetime] = None
    error_detail: Optional[str] = None
