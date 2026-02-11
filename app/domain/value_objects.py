"""Domain value objects — immutable, validated, side-effect-free."""

from __future__ import annotations

import hashlib
import re
from enum import Enum
from urllib.parse import urlparse, urlunparse


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class ArticleStatus(str, Enum):
    NEW = "new"
    SENT = "sent"
    ARCHIVED = "archived"
    BLACKLISTED = "blacklisted"


class Tag(str, Enum):
    DISTRIBUTED_SYSTEMS = "distributed_systems"
    SCALABILITY = "scalability"
    CACHING = "caching"
    CONSISTENCY = "consistency"
    CAP_THEOREM = "cap_theorem"
    QUEUES = "queues"
    DATABASES = "databases"
    MICROSERVICES = "microservices"
    SRE = "sre"


# ---------------------------------------------------------------------------
# Value objects
# ---------------------------------------------------------------------------


class NormalizedURL:
    """Deterministic URL normalisation for deduplication.

    Rules applied (in order):
      1. Lowercase scheme + host.
      2. Strip default ports (80 for http, 443 for https).
      3. Strip trailing slash on bare path.
      4. Strip common tracking params (utm_*, fbclid, gclid, ref).
      5. Sort remaining query params alphabetically.
      6. Drop fragment entirely.
    """

    _TRACKING_PARAMS = {"utm_source", "utm_medium", "utm_campaign", "utm_term",
                        "utm_content", "fbclid", "gclid", "ref"}

    def __init__(self, raw_url: str) -> None:
        self._raw = raw_url
        self._value = self._normalize(raw_url)

    # -- public ----------------------------------------------------------------

    @property
    def value(self) -> str:
        return self._value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, NormalizedURL) and self._value == other._value

    def __hash__(self) -> int:
        return hash(self._value)

    def __repr__(self) -> str:  # pragma: no cover
        return f"NormalizedURL({self._value!r})"

    # -- private ---------------------------------------------------------------

    @classmethod
    def _normalize(cls, url: str) -> str:
        parsed = urlparse(url.strip())

        scheme = parsed.scheme.lower() or "https"
        host = parsed.hostname or ""
        port = parsed.port

        # Strip default ports
        if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
            port = None

        netloc = host if port is None else f"{host}:{port}"

        # Strip trailing slash on bare path
        path = parsed.path.rstrip("/") or ""

        # Filter + sort query params
        if parsed.query:
            params = [
                p for p in parsed.query.split("&")
                if p.split("=", 1)[0].lower() not in cls._TRACKING_PARAMS
            ]
            query = "&".join(sorted(params))
        else:
            query = ""

        return urlunparse((scheme, netloc, path, "", query, ""))


class ContentHash:
    """SHA-256 fingerprint of article body text (whitespace-normalised)."""

    def __init__(self, body_text: str) -> None:
        cleaned = re.sub(r"\s+", " ", body_text.strip()).lower()
        self._value = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()

    @property
    def value(self) -> str:
        return self._value

    def __eq__(self, other: object) -> bool:
        return isinstance(other, ContentHash) and self._value == other._value

    def __hash__(self) -> int:
        return hash(self._value)

    def __repr__(self) -> str:  # pragma: no cover
        return f"ContentHash({self._value!r})"
