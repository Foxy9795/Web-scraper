from app.services.search_rank import relevance, group_bonus, title_match, rating_signal


def _it(**k):
    base = {"title": "LEGO Harry Potter Hogwarts Castle", "price": 99.0, "store_pos": 1, "kind": "product"}
    base.update(k)
    return base


def test_phrase_and_all_words_beat_partial_matches():
    q = "harry potter"
    assert title_match("LEGO Harry Potter Hogwarts Castle", q) > title_match("Potter's Wheel clay kit", q)
    assert title_match("Harry and the Potter set", q) < title_match("Harry Potter set", q)


def test_accessory_and_unpriced_sink():
    q = "harry potter"
    assert relevance(_it(kind="accessory"), q) < relevance(_it(), q) - 5
    assert relevance(_it(price=None), q) < relevance(_it(), q)


def test_unknown_rating_is_zero_never_a_default():
    assert rating_signal(None, None) == 0.0
    assert rating_signal(4.8, None) == 0.0
    assert rating_signal(4.8, 5000) > rating_signal(4.8, 5)
    assert rating_signal(0, 100) == 0.0


def test_store_own_order_and_many_stores_help():
    q = "harry potter"
    assert relevance(_it(store_pos=1), q) > relevance(_it(store_pos=25), q)
    assert group_bonus(4) > group_bonus(2) > group_bonus(1) == 0.0


def test_popular_product_outranks_unrelated_junk():
    q = "harry potter"
    popular = _it(rating=4.8, review_count=2400)
    junk = _it(title="Baby pajamas family set", store_pos=2)
    assert relevance(popular, q) > relevance(junk, q)
