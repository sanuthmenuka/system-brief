"""Admin routes — article management (list, pin, blacklist, score override)."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.api.dependencies import get_article_repo, get_export_articles
from app.domain.value_objects import ArticleStatus

router = APIRouter(prefix="/admin/articles", tags=["admin-articles"])


# ---------------------------------------------------------------------------
# Request / Response models
# ---------------------------------------------------------------------------


class ArticleOut(BaseModel):
    id: int
    title: str
    canonical_url: str
    site: str
    quality_score: float
    status: str
    pinned: bool

    model_config = {"from_attributes": True}


class PinRequest(BaseModel):
    article_id: int
    pinned: bool


class BlacklistRequest(BaseModel):
    # Provide either a URL or a domain — not both required
    url: Optional[str] = None
    domain: Optional[str] = None


class ScoreOverrideRequest(BaseModel):
    article_id: int
    score: float


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.get("/", response_model=List[ArticleOut])
async def list_articles(status_filter: str = "new", limit: int = 50) -> List[ArticleOut]:
    """List articles filtered by status."""
    repo = await get_article_repo()
    articles = await repo.list_by_status(status_filter, limit=limit)
    return [
        ArticleOut(
            id=a.id,
            title=a.title,
            canonical_url=a.canonical_url,
            site=a.site,
            quality_score=a.quality_score,
            status=a.status.value,
            pinned=a.pinned,
        )
        for a in articles
    ]


@router.post("/pin")
async def pin_article(body: PinRequest) -> dict:
    """Pin or unpin an article (always eligible for digest selection)."""
    repo = await get_article_repo()
    article = await repo.get_by_canonical_url("")  # placeholder — real impl uses get_by_id
    # For simplicity, we update directly via the repo pattern:
    # In a full impl you'd add get_by_id to the port.
    # Here we demonstrate the intent:
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Requires get_by_id port method")


@router.post("/blacklist")
async def blacklist(body: BlacklistRequest) -> dict:
    """Blacklist a specific URL or all articles from a domain."""
    if not body.url and not body.domain:
        raise HTTPException(status_code=400, detail="Provide url or domain")

    repo = await get_article_repo()
    if body.url:
        await repo.blacklist_url(body.url)
    if body.domain:
        await repo.blacklist_domain(body.domain)
    return {"status": "ok", "blacklisted": body.url or body.domain}


@router.post("/score-override")
async def override_score(body: ScoreOverrideRequest) -> dict:
    """Manually override the quality_score for an article."""
    # Same note as pin — needs get_by_id; demonstrating the pattern:
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Requires get_by_id port method")


@router.post("/export/json")
async def export_json(status_filter: Optional[str] = None, limit: int = 100) -> dict:
    """Export articles to JSON file.

    Args:
        status_filter: Filter by article status (e.g., "new", "scored"). If None, exports all.
        limit: Maximum number of articles to export (default: 100)

    Returns:
        JSON response with the path to the created file
    """
    export_service = await get_export_articles()
    filepath = await export_service.export_to_json(status=status_filter, limit=limit)
    return {"status": "ok", "format": "json", "filepath": filepath}


@router.post("/export/csv")
async def export_csv(status_filter: Optional[str] = None, limit: int = 100) -> dict:
    """Export articles to CSV file.

    Args:
        status_filter: Filter by article status (e.g., "new", "scored"). If None, exports all.
        limit: Maximum number of articles to export (default: 100)

    Returns:
        JSON response with the path to the created file
    """
    export_service = await get_export_articles()
    filepath = await export_service.export_to_csv(status=status_filter, limit=limit)
    return {"status": "ok", "format": "csv", "filepath": filepath}
