import pytest
from sqlalchemy import func, select

from app.models.store import Store
from app.services.product_ingestion import ProductIngestionService
from app.scraper.cascade import ScraperCascade


@pytest.mark.asyncio
async def test_failed_scrape_does_not_create_store_row(db_session, monkeypatch):
    async def blocked_scrape(_self, _url):
        return None, "FAILED"

    monkeypatch.setattr(ScraperCascade, "scrape", blocked_scrape)
    before = await db_session.scalar(select(func.count()).select_from(Store))

    with pytest.raises(ValueError, match="blocked or unable"):
        await ProductIngestionService.ingest_url(
            db_session, "https://previously-unknown-retailer.example/item/1"
        )

    after = await db_session.scalar(select(func.count()).select_from(Store))
    assert after == before
