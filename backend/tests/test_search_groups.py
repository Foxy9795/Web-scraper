from app.services.search_groups import group_search_items


def _it(n, title, store):
    return {"item_id": f"i{n}", "title": title, "url": f"https://{store}/p/{n}", "store_domain": store}


def test_same_product_in_two_stores_is_grouped():
    items = [
        _it(1, "Elemis Pro-Collagen Black Cherry Cleansing Balm 100g", "a.example"),
        _it(2, "Elemis Pro-Collagen Black Cherry Cleansing Balm (100g)", "b.example"),
        _it(3, "Completely Different Garden Hose 25m", "c.example"),
    ]
    groups = group_search_items(items)
    assert len(groups) == 1
    assert groups[0]["item_ids"] == ["i1", "i2"]
    assert groups[0]["stores"] == 2


def test_different_colour_or_size_is_not_merged():
    items = [
        _it(1, "Acme Runner Trainers Black Size 9 Mens", "a.example"),
        _it(2, "Acme Runner Trainers White Size 9 Mens", "b.example"),
    ]
    assert group_search_items(items) == []


def test_one_store_never_makes_a_group():
    items = [
        _it(1, "Acme Runner Trainers Black Mens Lightweight", "a.example"),
        _it(2, "Acme Runner Trainers Black Mens Lightweight", "a.example"),
    ]
    assert group_search_items(items) == []


def test_empty_and_untitled_items_are_ignored():
    assert group_search_items([]) == []
    assert group_search_items([{"item_id": "x", "title": "", "store_domain": "a.example"}]) == []
