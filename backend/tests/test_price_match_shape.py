"""The price-match answer must always carry every field the frontend reads (a short answer crashed the whole product page)."""
import pytest

from app.services.price_match import generate_price_match_dossier

FIELDS = {"is_eligible", "total_claims_found", "best_savings_amount", "best_savings_pct", "primary_claim", "all_claims", "generated_at"}
ONE_LISTING = [{"store_name": "Shop", "converted_price": 10.0, "in_stock": True, "data_source": "scraped_live"}]


@pytest.mark.parametrize("listings", [[], ONE_LISTING], ids=["no-listings", "one-listing"])
def test_a_product_with_fewer_than_two_listings_gets_a_complete_answer(listings):
    result = generate_price_match_dossier(product_title="Widget", brand="Acme", model_or_sku="W-1", listings=listings, user_currency="USD")
    assert FIELDS <= set(result), f"missing: {FIELDS - set(result)}"
    assert result["is_eligible"] is False and result["all_claims"] == [] and result["primary_claim"] is None


def test_two_listings_that_cannot_be_claimed_still_get_a_complete_answer():
    stale = [dict(ONE_LISTING[0], data_source="stale"), dict(ONE_LISTING[0], store_name="Other", data_source="unavailable")]
    result = generate_price_match_dossier(product_title="Widget", brand="Acme", model_or_sku="W-1", listings=stale, user_currency="USD")
    assert FIELDS <= set(result) and result["is_eligible"] is False
