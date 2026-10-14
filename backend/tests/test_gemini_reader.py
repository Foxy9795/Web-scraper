"""The Gemini reader believes the model only when its quote is verbatim on the page and says what the model says it says."""
import json

import pytest

from app.scraper import gemini_reader as gr

PAGE = ("<html><head><title>Acme Trail Shoe | Acme Outdoors</title></head><body><h1>Acme Trail Shoe</h1>"
        "<p>" + "Lightweight trail running shoe with a grippy outsole and a breathable mesh upper. " * 6 + "</p>"
        "<div class='x'>Now only $89.50 incl. free returns</div><div>Or from $22.38/mo with financing</div></body></html>")
TEXT = " ".join(["Acme Trail Shoe Lightweight trail running shoe with a grippy outsole and a breathable mesh upper." * 3, "Now only $89.50 incl. free returns", "Or from $22.38/mo with financing"])
TITLE = "Acme Trail Shoe Acme Trail Shoe | Acme Outdoors"


def reply(**kw):
    base = {"title": "Acme Trail Shoe", "price": 89.5, "currency": "USD", "quote": "Now only $89.50"}
    base.update(kw)
    return json.dumps(base)


def test_a_price_with_a_verbatim_quote_is_accepted():
    data = gr.check_reply(reply(), TEXT, TITLE, "acme.example")
    assert data and data.price == 89.5 and data.currency == "USD" and data.resolution_layer == "L3_GEMINI_READER"


@pytest.mark.parametrize("raw", [
    reply(quote="Now only $79.50"),                       # a quote that is not on the page
    reply(price=79.5),                                    # the quote says 89.50, the model says 79.50
    reply(quote="Or from $22.38/mo", price=22.38),        # a monthly instalment
    reply(title="Garden Hose Reel"),                      # a different product than the page is about
    reply(price=None),                                    # the model found no price
    "not json at all",
    reply(quote="x" * 200),                               # an over-long quote
])
def test_everything_else_is_refused(raw):
    assert gr.check_reply(raw, TEXT, TITLE, "acme.example") is None


@pytest.mark.asyncio
async def test_read_price_calls_the_model_once_and_validates():
    calls = []

    async def fake(prompt):
        calls.append(prompt)
        return reply()

    data = await gr.read_price(PAGE, "https://acme.example/p/trail-shoe", "acme.example", fake)
    assert data and data.price == 89.5 and data.url == "https://acme.example/p/trail-shoe" and data.store_domain == "acme.example"
    assert len(calls) == 1 and "<page>" in calls[0] and "untrusted" in calls[0]


@pytest.mark.asyncio
async def test_a_failing_or_missing_model_gives_an_honest_gap():
    async def boom(prompt):
        raise RuntimeError("quota")

    async def nothing(prompt):
        return None

    assert await gr.read_price(PAGE, "https://acme.example/p/x", "acme.example", boom) is None
    assert await gr.read_price(PAGE, "https://acme.example/p/x", "acme.example", nothing) is None
    assert await gr.read_price("<html><title>x</title></html>", "https://acme.example/p/x", "acme.example", nothing) is None


def test_a_quote_figure_must_be_a_whole_number_on_the_page_not_part_of_a_bigger_one():
    page = "Acme Trail Shoe\nOur price: $129.99 per pair. Add to cart. " + "More about the shoe. " * 20
    reply = '{"price": 12, "currency": "USD", "quote": "$12", "title": "Acme Trail Shoe"}'
    assert gr.check_reply(reply, page, "Acme Trail Shoe", "shop.example") is None
    good = '{"price": 129.99, "currency": "USD", "quote": "$129.99", "title": "Acme Trail Shoe"}'
    assert gr.check_reply(good, page, "Acme Trail Shoe", "shop.example").price == 129.99


def test_a_reply_without_any_currency_is_refused_not_labelled_usd():
    page = "Acme Trail Shoe 129.99 only. " + "Filler text for the page. " * 20
    reply = '{"price": 129.99, "currency": "", "quote": "129.99 only", "title": "Acme Trail Shoe"}'
    assert gr.check_reply(reply, page, "Acme Trail Shoe", "shop.example") is None
