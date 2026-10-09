"""
test_deals_feed.py — Tests for RSS 2.0 XML and JSON Feed 1.1 Syndication Endpoints.
"""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_deals_rss_feed_xml_schema(client: AsyncClient):
    resp = await client.get("/api/v1/deals/feed.xml")
    assert resp.status_code == 200
    assert "application/rss+xml" in resp.headers.get("content-type", "")
    assert "<rss version=\"2.0\"" in resp.text
    assert "<channel>" in resp.text
    assert "<title>PriceHound Deals &amp; Steals Radar</title>" in resp.text


@pytest.mark.asyncio
async def test_deals_json_feed_schema(client: AsyncClient):
    resp = await client.get("/api/v1/deals/feed.json")
    assert resp.status_code == 200
    data = resp.json()
    assert data["version"] == "https://jsonfeed.org/version/1.1"
    assert "PriceHound" in data["title"]
    assert "items" in data
    assert isinstance(data["items"], list)
