"""SQLAlchemy engine + async session factory.

Switches between Postgres (production / Supabase) and SQLite (local dev)
based on the DATABASE_URL env var handled by app.config.
"""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import settings

# Translate sync-style URLs that users may paste from Supabase dashboards
_url = settings.database_url

# asyncpg driver for postgres, aiosqlite for sqlite
if _url.startswith("postgres://"):
    _url = _url.replace("postgres://", "postgresql+asyncpg://", 1)
elif _url.startswith("postgresql://"):
    _url = _url.replace("postgresql://", "postgresql+asyncpg://", 1)
elif _url.startswith("sqlite:///"):
    _url = _url.replace("sqlite:///", "sqlite+aiosqlite:///", 1)

engine = create_async_engine(
    _url,
    echo=settings.debug,
    pool_pre_ping=True,
    # SQLite does not support pool_size / max_overflow
    **({"pool_size": 5, "max_overflow": 10} if "sqlite" not in _url else {}),
)

AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
