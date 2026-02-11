"""Port interfaces (ABCs) — the only contracts the application layer sees.

Infrastructure adapters implement these.  Nothing in domain/ or application/
imports from infrastructure/.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date
from typing import List, Optional

from app.domain.entities import (
    Article,
    Delivery,
    OutboxMessage,
    Source,
    Subscriber,
)


# ---------------------------------------------------------------------------
# Repository ports
# ---------------------------------------------------------------------------


class ArticleRepository(ABC):
    @abstractmethod
    async def get_by_canonical_url(self, url: str) -> Optional[Article]: ...

    @abstractmethod
    async def get_by_normalized_url(self, url: str) -> Optional[Article]: ...

    @abstractmethod
    async def get_by_content_hash(self, content_hash: str) -> Optional[Article]: ...

    @abstractmethod
    async def save(self, article: Article) -> Article: ...

    @abstractmethod
    async def update(self, article: Article) -> Article: ...

    @abstractmethod
    async def list_by_status(self, status: str, limit: int = 50) -> List[Article]: ...

    @abstractmethod
    async def blacklist_url(self, url: str) -> None: ...

    @abstractmethod
    async def blacklist_domain(self, domain: str) -> None: ...


class SourceRepository(ABC):
    @abstractmethod
    async def list_active(self) -> List[Source]: ...

    @abstractmethod
    async def save(self, source: Source) -> Source: ...

    @abstractmethod
    async def get_by_id(self, source_id: int) -> Optional[Source]: ...


class SubscriberRepository(ABC):
    @abstractmethod
    async def list_opted_in(self) -> List[Subscriber]: ...

    @abstractmethod
    async def get_by_phone(self, phone: str) -> Optional[Subscriber]: ...

    @abstractmethod
    async def save(self, subscriber: Subscriber) -> Subscriber: ...

    @abstractmethod
    async def update(self, subscriber: Subscriber) -> Subscriber: ...


class DeliveryRepository(ABC):
    @abstractmethod
    async def save(self, delivery: Delivery) -> Delivery: ...

    @abstractmethod
    async def get_by_subscriber(self, subscriber_id: int, limit: int = 30) -> List[Delivery]: ...

    @abstractmethod
    async def get_recently_sent_article_ids(self, days: int = 7) -> List[int]: ...


class OutboxRepository(ABC):
    @abstractmethod
    async def save(self, message: OutboxMessage) -> OutboxMessage: ...

    @abstractmethod
    async def get_pending(self, limit: int = 100) -> List[OutboxMessage]: ...

    @abstractmethod
    async def mark_sent(self, message_id: int, twilio_sid: str) -> None: ...

    @abstractmethod
    async def mark_failed(self, message_id: int, error: str, increment_attempts: bool = True) -> None: ...

    @abstractmethod
    async def exists_by_idempotency_key(self, key: str) -> bool: ...


# ---------------------------------------------------------------------------
# Acquisition port (Strategy)
# ---------------------------------------------------------------------------


class ContentAcquirer(ABC):
    """Strategy interface — RSS acquirer and scraper acquirer both implement this."""

    @abstractmethod
    async def acquire(self, sources: List[Source]) -> List[Article]:
        """Given a list of matching sources, return raw (unsaved) Article objects."""
        ...


# ---------------------------------------------------------------------------
# Scoring port (Strategy)
# ---------------------------------------------------------------------------


class ScoringPolicy(ABC):
    """Pluggable scoring strategy."""

    @abstractmethod
    async def score(self, article: Article, recently_sent_ids: List[int]) -> float:
        """Return a quality score in [0, 100]."""
        ...


# ---------------------------------------------------------------------------
# WhatsApp provider port (Adapter)
# ---------------------------------------------------------------------------


class WhatsAppProvider(ABC):
    """Adapter — send a single message to one subscriber."""

    @abstractmethod
    async def send_message(
        self,
        to_phone: str,
        body: str,
        idempotency_key: str,
    ) -> str:
        """Send *body* to *to_phone*.  Return the provider message ID (e.g. Twilio SID).

        Raise on hard failure; caller is responsible for retry logic.
        """
        ...
