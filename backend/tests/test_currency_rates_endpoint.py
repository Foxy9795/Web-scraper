import pytest


@pytest.mark.asyncio
async def test_rates_endpoint_reports_base_rates_and_whether_they_are_live(client):
    body = (await client.get("/api/v1/currency/rates")).json()
    assert body["base"] == "USD" and body["rates"]["USD"] == 1.0 and body["rates"]["INR"] > 0
    assert isinstance(body["is_live"], bool) and "source" in body
    if not body["is_live"]:
        assert body["as_of"] is None and "approximate" in body["source"]
