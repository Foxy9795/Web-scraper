"""The B&H resolver used to take the first search card whose title loosely matched the URL slug: a 5060 Ti page came back as a $1,899 RTX 5080."""
import asyncio

from app.scraper import enterprise_api_resolvers as ear

CARD = """
<div data-selenium="miniProductPage">
  <a data-selenium="miniProductPageProductNameLink" href="{href}"><span data-selenium="miniProductPageName">{title}</span></a>
  <span data-selenium="uppedDecimalPrice"><span data-selenium="uppedDecimalPriceFirst">${whole}</span><sup data-selenium="uppedDecimalPriceSecond">{cents}</sup></span>
</div>"""

PAGE = "<html><body>" + CARD.format(href="/c/product/1111111-REG/asus_tuf_rtx5080.html", title="ASUS GeForce RTX 5080 TUF GAMING OC Graphics Card", whole="1,899", cents="00") \
    + CARD.format(href="/c/product/1952297-REG/asus_dual_rtx5060ti_o16g.html", title="ASUS GeForce RTX 5060 Ti Dual OC 16GB Graphics Card", whole="799", cents="99") + "</body></html>"


class _Resp:
    status_code = 200
    text = PAGE


class _Session:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


async def _fake_get(*a, **k):
    return _Resp()


def _resolve(url, monkeypatch):
    monkeypatch.setattr(ear, "AsyncSession", lambda **k: _Session())
    monkeypatch.setattr(ear, "get_with_retry", _fake_get)
    return asyncio.run(ear.EnterpriseApiResolvers().resolve_bhphoto(url))


def test_card_with_the_same_product_id_is_chosen_not_the_first_card(monkeypatch):
    data = _resolve("https://www.bhphotovideo.com/c/product/1952297-REG/asus_dual_rtx5060ti_o16g_dual_geforce_rtx_5060.html", monkeypatch)
    assert data is not None and data.price == 799.99 and "5060" in data.title


def test_no_card_with_that_id_means_no_answer(monkeypatch):
    assert _resolve("https://www.bhphotovideo.com/c/product/9999999-REG/asus_dual_rtx5060ti_o16g.html", monkeypatch) is None


PDP = """<html><body><h1>ASUS GeForce RTX 5060 Ti Dual OC 16GB Graphics Card</h1>
<span data-selenium="pricingPrice">$799.99</span><span data-selenium="stockStatus">In Stock</span></body></html>"""


def test_product_page_is_read_first_and_labelled_as_page_dom(monkeypatch):
    class _PdpResp(_Resp):
        text = PDP

    async def get(session, url, **k):
        assert "/c/product/1952297-REG/" in url and "search" not in url
        return _PdpResp()

    monkeypatch.setattr(ear, "AsyncSession", lambda **k: _Session())
    monkeypatch.setattr(ear, "get_with_retry", get)
    data = asyncio.run(ear.EnterpriseApiResolvers().resolve_bhphoto("https://www.bhphotovideo.com/c/product/1952297-REG/asus_dual_rtx5060ti_o16g.html"))
    assert data.price == 799.99 and data.price_source == "PAGE_DOM" and data.in_stock_known and data.stock_status == "in_stock"
