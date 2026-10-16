"""GTIN validation (services/gtin.py) and its use in product matching: only a real barcode may merge products at confidence 1.0."""
import pytest

from app.services.gtin import gtin_variants, valid_gtin
from app.services.matching import resolve_or_create_product

UPC_A = "036000291452"          # real UPC-A (Kleenex)
EAN_13 = "4006381333931"       # real EAN-13 (Stabilo Boss)
GTIN_8 = "96385074"            # real EAN-8


def test_real_barcodes_are_accepted_in_every_length():
    assert valid_gtin(UPC_A) == UPC_A and valid_gtin(EAN_13) == EAN_13 and valid_gtin(GTIN_8) == GTIN_8
    assert valid_gtin("00036000291452") == "00036000291452"                  # GTIN-14 spelling of the UPC
    assert valid_gtin(" 4006381-333931 ") == EAN_13 and valid_gtin("4006 3813 33931") == EAN_13


@pytest.mark.parametrize("junk", [None, "", "  ", "0000000000000", "1111111111111", "123456789", "036000291453", "4006381333932",
                                  "SKU-12345", "B0F4DX2GLY", "4006381333931x", "12345678901234567", "4.006381333931e12"])
def test_junk_values_are_rejected(junk):
    assert valid_gtin(junk) is None


def test_padded_spellings_are_the_same_barcode():
    assert set(gtin_variants(UPC_A)) == {UPC_A, "0" + UPC_A, "00" + UPC_A}
    assert set(gtin_variants("0" + UPC_A)) == {UPC_A, "0" + UPC_A, "00" + UPC_A}
    assert set(gtin_variants(EAN_13)) == {EAN_13, "0" + EAN_13} and gtin_variants(GTIN_8) == [GTIN_8]   # a real EAN-13 (no leading zero) has no UPC-A form


@pytest.mark.asyncio
async def test_junk_gtin_never_merges_products_and_is_not_stored(db_session):
    a, conf_a = await resolve_or_create_product(db_session, "Acme Widget Pro 64GB", gtin="0000000000000", category="Electronics")
    b, conf_b = await resolve_or_create_product(db_session, "Zenith Toaster Oven XL", gtin="0000000000000", category="Appliances")
    assert a.id != b.id and a.gtin is None and b.gtin is None


@pytest.mark.asyncio
async def test_upc_and_ean_spellings_of_one_barcode_merge(db_session):
    first, _ = await resolve_or_create_product(db_session, "Kleenex Ultra Soft Facial Tissue 3 Pack", gtin=UPC_A, category="Household")
    assert first.gtin == UPC_A
    other, confidence = await resolve_or_create_product(db_session, "Completely different title text", gtin="0" + UPC_A, category="Household")
    assert other.id == first.id and confidence == 1.0
    different, _ = await resolve_or_create_product(db_session, "Stabilo Boss Highlighter", gtin=EAN_13, category="Office")
    assert different.id != first.id
