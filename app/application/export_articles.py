"""Use case: ExportArticles

Exports articles to JSON or CSV format for external analysis or archival.
Creates timestamped export files in the configured exports directory.
"""

from __future__ import annotations

import csv
import json
import logging
from datetime import date, datetime
from pathlib import Path
from typing import List

from app.domain.entities import Article
from app.domain.ports import ArticleRepository

logger = logging.getLogger(__name__)


class ExportArticles:
    """Application-level use case for exporting articles to files."""

    def __init__(
        self,
        article_repo: ArticleRepository,
        exports_dir: str = "./exports",
    ) -> None:
        self._article_repo = article_repo
        self._exports_dir = Path(exports_dir)

        # Ensure exports directory exists
        self._exports_dir.mkdir(parents=True, exist_ok=True)

    async def export_to_json(
        self,
        status: str | None = None,
        limit: int = 100,
        filename: str | None = None,
    ) -> str:
        """Export articles to JSON file.

        Args:
            status: Filter by article status (e.g., "new", "scored"). If None, exports all.
            limit: Maximum number of articles to export
            filename: Custom filename. If None, generates timestamp-based name.

        Returns:
            Path to the created JSON file
        """
        articles = await self._fetch_articles(status, limit)

        if not filename:
            timestamp = datetime.utcnow().strftime("%Y-%m-%d_%H%M%S")
            filename = f"articles_{timestamp}.json"

        filepath = self._exports_dir / filename

        # Convert articles to dictionaries
        articles_data = [self._article_to_dict(article) for article in articles]

        # Write JSON file
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "exported_at": datetime.utcnow().isoformat(),
                    "count": len(articles_data),
                    "status_filter": status,
                    "articles": articles_data,
                },
                f,
                indent=2,
                default=str,  # Handle datetime serialization
            )

        logger.info("Exported %d articles to JSON: %s", len(articles), filepath)
        return str(filepath)

    async def export_to_csv(
        self,
        status: str | None = None,
        limit: int = 100,
        filename: str | None = None,
    ) -> str:
        """Export articles to CSV file.

        Args:
            status: Filter by article status (e.g., "new", "scored"). If None, exports all.
            limit: Maximum number of articles to export
            filename: Custom filename. If None, generates timestamp-based name.

        Returns:
            Path to the created CSV file
        """
        articles = await self._fetch_articles(status, limit)

        if not filename:
            timestamp = datetime.utcnow().strftime("%Y-%m-%d_%H%M%S")
            filename = f"articles_{timestamp}.csv"

        filepath = self._exports_dir / filename

        # Define CSV columns
        fieldnames = [
            "id",
            "title",
            "canonical_url",
            "author",
            "site",
            "published_date",
            "summary",
            "tags",
            "quality_score",
            "status",
            "pinned",
            "discovered_at",
        ]

        # Write CSV file
        with open(filepath, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for article in articles:
                row = {
                    "id": article.id,
                    "title": article.title,
                    "canonical_url": article.canonical_url,
                    "author": article.author or "",
                    "site": article.site,
                    "published_date": article.published_date.isoformat() if article.published_date else "",
                    "summary": article.summary,
                    "tags": ",".join([tag.value for tag in article.tags]) if article.tags else "",
                    "quality_score": article.quality_score if article.quality_score else "",
                    "status": article.status.value if article.status else "",
                    "pinned": article.pinned,
                    "discovered_at": article.discovered_at.isoformat() if article.discovered_at else "",
                }
                writer.writerow(row)

        logger.info("Exported %d articles to CSV: %s", len(articles), filepath)
        return str(filepath)

    async def export_daily_digest(
        self,
        export_date: date | None = None,
        format: str = "json",
    ) -> str:
        """Export the daily digest (top scored articles) for a specific date.

        Args:
            export_date: Date to export. Defaults to today.
            format: "json" or "csv"

        Returns:
            Path to the created export file
        """
        if export_date is None:
            export_date = date.today()

        # Get scored articles (typically the daily selection)
        articles = await self._article_repo.list_by_status("scored", limit=50)

        # Filter by discovered date (articles discovered on this date)
        daily_articles = [
            a for a in articles
            if a.discovered_at and a.discovered_at.date() == export_date
        ]

        # Sort by score (highest first)
        daily_articles.sort(
            key=lambda a: (a.pinned, a.score_override or a.quality_score or 0),
            reverse=True
        )

        filename = f"digest_{export_date.isoformat()}.{format}"

        if format == "csv":
            return await self._export_articles_to_csv(daily_articles, filename)
        else:
            return await self._export_articles_to_json(daily_articles, filename)

    # -- private ---------------------------------------------------------------

    async def _fetch_articles(self, status: str | None, limit: int) -> List[Article]:
        """Fetch articles from repository based on status filter."""
        if status:
            return await self._article_repo.list_by_status(status, limit=limit)
        else:
            # If no status filter, get all recent articles by fetching multiple statuses
            all_articles = []
            for s in ["new", "scored", "sent"]:
                articles = await self._article_repo.list_by_status(s, limit=limit)
                all_articles.extend(articles)

            # Remove duplicates and limit
            seen_ids = set()
            unique = []
            for article in all_articles:
                if article.id not in seen_ids:
                    seen_ids.add(article.id)
                    unique.append(article)
                if len(unique) >= limit:
                    break

            return unique

    def _article_to_dict(self, article: Article) -> dict:
        """Convert Article entity to dictionary for JSON export."""
        return {
            "id": article.id,
            "title": article.title,
            "canonical_url": article.canonical_url,
            "normalized_url": article.normalized_url,
            "author": article.author,
            "site": article.site,
            "published_date": article.published_date.isoformat() if article.published_date else None,
            "summary": article.summary,
            "tags": [tag.value for tag in article.tags] if article.tags else [],
            "content_hash": article.content_hash,
            "quality_score": article.quality_score,
            "status": article.status.value if article.status else None,
            "pinned": article.pinned,
            "score_override": article.score_override,
            "discovered_at": article.discovered_at.isoformat() if article.discovered_at else None,
        }

    async def _export_articles_to_json(self, articles: List[Article], filename: str) -> str:
        """Helper to export a specific list of articles to JSON."""
        filepath = self._exports_dir / filename
        articles_data = [self._article_to_dict(article) for article in articles]

        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "exported_at": datetime.utcnow().isoformat(),
                    "count": len(articles_data),
                    "articles": articles_data,
                },
                f,
                indent=2,
                default=str,
            )

        logger.info("Exported %d articles to JSON: %s", len(articles), filepath)
        return str(filepath)

    async def _export_articles_to_csv(self, articles: List[Article], filename: str) -> str:
        """Helper to export a specific list of articles to CSV."""
        filepath = self._exports_dir / filename
        fieldnames = [
            "id", "title", "canonical_url", "author", "site",
            "published_date", "summary", "tags", "quality_score",
            "status", "pinned", "discovered_at",
        ]

        with open(filepath, "w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()

            for article in articles:
                row = {
                    "id": article.id,
                    "title": article.title,
                    "canonical_url": article.canonical_url,
                    "author": article.author or "",
                    "site": article.site,
                    "published_date": article.published_date.isoformat() if article.published_date else "",
                    "summary": article.summary,
                    "tags": ",".join([tag.value for tag in article.tags]) if article.tags else "",
                    "quality_score": article.quality_score if article.quality_score else "",
                    "status": article.status.value if article.status else "",
                    "pinned": article.pinned,
                    "discovered_at": article.discovered_at.isoformat() if article.discovered_at else "",
                }
                writer.writerow(row)

        logger.info("Exported %d articles to CSV: %s", len(articles), filepath)
        return str(filepath)
