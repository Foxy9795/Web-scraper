"""Reading products out of any store's search-results page: structured data, shipped JSON, and cards read one card at a time (never a list)."""
import json

from app.scraper.search_page_parser import looks_like_product_address, parse_search_page

PAD = "<p>" + "filler " * 120 + "</p>"          # the parser ignores pages that are nearly empty


def test_json_ld_products_give_price_picture_and_stock():
    ld = {"@context": "https://schema.org", "@type": "ItemList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "item": {"@type": "Product", "name": "Acme Phone X 128GB", "url": "/products/acme-phone-x", "image": ["https://cdn.x/p1.jpg"],
                                                       "offers": {"@type": "Offer", "price": "499.00", "priceCurrency": "EUR", "availability": "https://schema.org/InStock"}}},
        {"@type": "ListItem", "position": 2, "item": {"@type": "Product", "name": "Acme Phone Y 256GB", "url": "/products/acme-phone-y",
                                                       "offers": {"price": "699", "priceCurrency": "EUR", "availability": "https://schema.org/OutOfStock"}}}]}
    html = f"<html><body>{PAD}<script type='application/ld+json'>{json.dumps(ld)}</script></body></html>"
    got = parse_search_page(html, "https://shop.example/search?q=phone", "shop.example", "acme phone")
    assert [(g["title"], g["price"], g["currency"], g["in_stock"]) for g in got] == [("Acme Phone X 128GB", 499.0, "EUR", True), ("Acme Phone Y 256GB", 699.0, "EUR", False)]
    assert got[0]["url"] == "https://shop.example/products/acme-phone-x" and got[0]["image_url"] == "https://cdn.x/p1.jpg"


def test_cards_are_read_one_card_at_a_time_never_from_a_list():
    cards = "".join(
        f"""<li class="product-card"><a href="/products/{slug}"><img data-src="/img/{slug}.jpg" alt=""><span>{title}</span></a>
        <span class="price"><span class="old-price">$999.00</span> <span class="price-now">${price}</span></span></li>"""
        for slug, title, price in [("blue-widget-pro", "Blue Widget Pro 2025", "129.00"), ("red-widget-max", "Red Widget Max 2025", "249.50")])
    html = f"<html><body>{PAD}<ul class='grid'>{cards}</ul><a href='/collections/all'>All collections</a><a href='/cart'>Cart</a></body></html>"
    got = {g["title"]: g for g in parse_search_page(html, "https://shop.example/search?q=widget", "shop.example", "widget")}
    assert set(got) == {"Blue Widget Pro 2025", "Red Widget Max 2025"}                    # menu, collection and cart links are not products
    assert got["Blue Widget Pro 2025"]["price"] == 129.0 and got["Red Widget Max 2025"]["price"] == 249.5      # the struck-through $999 is not the price, and each card keeps its own
    assert got["Blue Widget Pro 2025"]["image_url"] == "https://shop.example/img/blue-widget-pro.jpg"
    assert got["Red Widget Max 2025"]["image_url"] == "https://shop.example/img/red-widget-max.jpg"


def test_shipped_json_with_name_address_and_price_is_read():
    data = {"props": {"results": {"hits": [
        {"name": "Trail Runner Shoe GTX", "url": "/p/trail-runner-shoe-gtx-12345", "price": {"value": 89.9}, "currency": "GBP", "image": {"url": "https://i.x/s.jpg"}},
        {"name": "Menu item", "url": "/about", "price": 1}]}}}
    html = f"<html><body>{PAD}<script id='__NEXT_DATA__' type='application/json'>{json.dumps(data)}{' ' * 300}</script></body></html>"
    got = parse_search_page(html, "https://store.example/search?q=trail+shoe", "store.example", "trail shoe")
    assert len(got) == 1 and got[0]["price"] == 89.9 and got[0]["currency"] == "GBP" and got[0]["image_url"] == "https://i.x/s.jpg"


def test_results_must_name_what_was_asked_and_stay_on_the_store():
    html = f"""<html><body>{PAD}<div><a href="/products/green-kettle-1l">Green Kettle 1L <img src="/k.jpg"></a><span class="price">£20.00</span></div>
    <div><a href="https://other.example/products/green-kettle-1l">Green Kettle elsewhere</a></div></body></html>"""
    assert [g["title"].split(" <")[0][:12] for g in parse_search_page(html, "https://shop.example/search?q=toaster", "shop.example", "toaster")] == []
    assert len(parse_search_page(html, "https://shop.example/search?q=kettle", "shop.example", "kettle")) == 1


def test_product_address_shapes():
    ok = ["https://a.com/products/x-y", "https://a.com/p/abc", "https://a.com/en/some-long-product-name-here", "https://a.com/shoes/air-max-90-white.html", "https://a.com/dp/B0ABCDEFGH"]
    bad = ["https://a.com/", "https://a.com/cart", "https://a.com/account/login", "https://a.com/collections/shoes", "https://a.com/search?q=x", "https://b.com/products/x", "mailto:a@a.com"]
    assert all(looks_like_product_address(u, "a.com") for u in ok)
    assert not any(looks_like_product_address(u, "a.com") for u in bad)
