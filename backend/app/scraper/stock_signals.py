"""

Text-based out-of-stock evidence that does not trust hidden markup.



Many stores ship a hidden "This product is currently unavailable, sign up to be notified" template (and "Sold out" badges for

other variants) on every product page. Matching those phrases against `soup.get_text()` marks a purchasable product as sold out

and, worse, used to delete its price. A phrase counts only when it is in visible text AND the page offers no active

add-to-cart control.

"""

import re

from typing import Iterable



from bs4 import BeautifulSoup, NavigableString, Tag



_ADD_TO_CART_RE = re.compile(
    r"add[\s_-]*to[\s_-]*(?:cart|bag|basket|trolley)|buy[\s_-]*now|"
    r"in den warenkorb|jetzt kaufen|ajouter au panier|acheter maintenant|ajouter à mon panier|"
    r"a[ñn]adir a la cesta|a[ñn]adir al carrito|comprar ahora|aggiungi al carrello|acquista ora|"
    r"in winkelwagen|toevoegen aan winkelwagen|nu kopen|adicionar ao carrinho|comprar agora|"
    r"dodaj do koszyka|kup teraz|l[äa]gg i varukorgen|k[öo]p nu|カートに入れる|今すぐ買う|أضف إلى السلة|اشتر الآن|sepete ekle|přidat do košíku|कार्ट में (?:डालें|जोड़ें)|अभी खरीदें|tambah ke keranjang|masukkan keranjang|beli sekarang|tambah ke troli|เพิ่มลงตะกร้า|ใส่ตะกร้า|ซื้อเลย|thêm vào giỏ hàng|mua ngay|장바구니|바로 ?구매|구매하기|加入购物车|加入購物車|加入购物篮|立即购买|立即購買|加入購物籃|в корзину|купить|додати до кошика|придбати|hemen al|sepete at|pridať do košíka|kosárba|vásárlás|adaugă în coș|cumpără|προσθήκη στο καλάθι|αγορά τώρα|lisää ostoskoriin|osta nyt|legg i handlekurv|kjøp nå|læg i kurv|køb nu|הוסף לסל|קנה עכשיו|добави в количката|dodaj u košaricu|dodaj v košarico", re.I)
# the control's own attributes are language-free in most shops (Amazon: id="add-to-cart-button", name="submit.add-to-cart")
_CART_ATTR_RE = re.compile(r"add[-_.]?to[-_.]?(?:cart|bag|basket)|buy[-_.]?now|addtocart|add2cart", re.I)
_HIDDEN_CLASSES = frozenset({"hidden", "d-none", "hide", "is-hidden", "invisible", "display-none", "u-hidden", "visually-hidden-input"})

_HIDDEN_STYLE_RE = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)

_SKIP_TAGS = frozenset({"script", "style", "template", "noscript", "head", "title"})

_AVAILABLE = frozenset({"instock", "limitedavailability", "onlineonly"})
_UNAVAILABLE = frozenset({
    "outofstock", "soldout", "discontinued", "backorder", "preorder", "presale",
    "comingsoon", "instoreonly", "reserved", "unavailable", "notinstock", "temporarilyunavailable",
})


def structured_stock(value: object) -> bool | None:
    """Interpret stated online availability, leaving missing or unrecognized values unknown."""
    if isinstance(value, dict):
        value = value.get("@id") or value.get("@value")
    if not isinstance(value, str):
        return None
    status = re.split(r"[/#:]", value.strip().casefold())[-1]
    status = re.sub(r"[\s_-]+", "", status)
    if status in _AVAILABLE:
        return True
    if status in _UNAVAILABLE:
        return False
    return None





def _is_hidden(el: Tag) -> bool:

    attrs = el.attrs or {}

    # React / Next.js streaming SSR keeps the RESOLVED content of a Suspense boundary in <div hidden id="S:n"> until its inline $RC script moves it into place: that is the
    # page's real content (buy button, stock line, price), not a hidden template. Pages saved before the script ran (any non-browser fetch) would otherwise look empty.
    if "hidden" in attrs and re.fullmatch(r"S:\d+", str(attrs.get("id", ""))):
        return str(attrs.get("aria-hidden", "")).lower() == "true" or bool(_HIDDEN_STYLE_RE.search(str(attrs.get("style", ""))))
    if "hidden" in attrs or str(attrs.get("aria-hidden", "")).lower() == "true":

        return True

    if _HIDDEN_STYLE_RE.search(str(attrs.get("style", ""))):

        return True

    classes = attrs.get("class") or []

    if isinstance(classes, str):

        classes = classes.split()

    return any(c.lower() in _HIDDEN_CLASSES for c in classes)





def _hidden_in_ancestry(node) -> bool:

    parent = node.parent

    while parent is not None:

        if getattr(parent, "name", None) in _SKIP_TAGS or (isinstance(parent, Tag) and _is_hidden(parent)):

            return True

        parent = parent.parent


    return False





def has_active_purchase_control(soup: BeautifulSoup) -> bool:

    """True when a visible, enabled add-to-cart / buy-now button exists."""

    for el in soup.select('button, input, a, [role="button"]'):

        label = " ".join(filter(None, [el.get_text(" ", strip=True), str(el.get("value", "")), str(el.get("aria-label", ""))]))

        ident = " ".join(str(el.get(a, "")) for a in ("id", "name", "data-testid", "data-test", "data-action", "data-button-state"))
        if not _ADD_TO_CART_RE.search(label) and not _CART_ATTR_RE.search(ident):

            continue

        attrs = el.attrs or {}

        if "disabled" in attrs or str(attrs.get("aria-disabled", "")).lower() == "true":

            continue

        if _is_hidden(el) or _hidden_in_ancestry(el):
            continue

        if any(node.has_attr("inert") or str(node.get("aria-disabled", "")).lower() == "true"
               or (node.name == "fieldset" and node.has_attr("disabled"))
               for node in (el, *el.parents) if isinstance(node, Tag)):

            continue

        return True

    return False





def visible_text_contains(soup: BeautifulSoup, phrases: Iterable[str]) -> bool:

    """True when any phrase appears in a text node that is not inside a hidden element, script, style or template."""

    needles = [p.lower() for p in phrases]

    for node in soup.find_all(string=True):

        if not isinstance(node, NavigableString):

            continue

        text = str(node).lower()

        if not any(n in text for n in needles):

            continue

        if not _hidden_in_ancestry(node):

            return True

    return False





# Visible "not purchasable yet" wording. Only trusted when the page offers no active add-to-cart (a hidden template or another variant can carry it).

NOT_YET_PHRASES = (

    "notify me",

    "notify me when this product is in stock",

    "notify me when in stock",

    "notify me when back in stock",

    "email me when in stock",

    "email me when back in stock",

    "email me when available",

    "available soon",

    "coming soon",

    "currently unavailable",

    "temporarily unavailable",

    "out of stock",
    "sold out",
    # the same statements in the languages of the stores PriceHound reads
    "derzeit nicht verfügbar", "nicht auf lager", "ausverkauft", "nicht lieferbar", "zurzeit nicht verfügbar", "momentan nicht verfügbar",
    "actuellement indisponible", "rupture de stock", "épuisé", "temporairement indisponible",
    "agotado", "sin existencias", "no disponible por el momento", "temporalmente agotado",
    "esaurito", "attualmente non disponibile",
    "niet op voorraad", "uitverkocht", "momenteel niet beschikbaar",
    "esgotado", "indisponível", "brak w magazynie", "slut i lager", "ikke på lager",
    "在庫切れ", "品切れ", "売り切れ", "現在在庫切れです", "نفذت الكمية",
    # more shop languages (owner, 2026-10-30: a page in another language must not leave stock unknown)
    "स्टॉक में नहीं", "आउट ऑफ स्टॉक", "उपलब्ध नहीं है", "स्टॉक खत्म",
    "stok habis", "stok kosong", "tidak tersedia", "kehabisan stok", "habis terjual",
    "สินค้าหมด", "หมดสต็อก", "ไม่มีสินค้า",
    "hết hàng", "tạm hết hàng", "ngừng kinh doanh",
    "품절", "일시품절", "재고 없음", "재입고 알림",
    "缺货", "缺貨", "售罄", "已售罄", "暂时无货", "暫時缺貨", "无货", "到货通知", "到貨通知",
    "нет в наличии", "товар закончился", "распродано", "временно отсутствует", "немає в наявності", "закінчився",
    "stokta yok", "tükendi", "geçici olarak temin edilemiyor",
    "není skladem", "vyprodáno", "momentálně nedostupné", "nie je skladom", "vypredané", "nedostupné",
    "nincs készleten", "elfogyott", "stoc epuizat", "indisponibil", "momentan indisponibil",
    "εξαντλήθηκε", "μη διαθέσιμο", "μη διαθέσιμο προσωρινά",
    "loppu varastosta", "ei varastossa", "tilapäisesti loppu", "utsolgt", "ikke på lager", "udsolgt", "midlertidigt udsolgt",
    "אזל מהמלאי", "לא במלאי", "изчерпан", "nedostupno", "rasprodano", "ni na zalogi", "razprodano",
    "vergriffen", "nicht vorrätig", "tijdelijk uitverkocht", "niet beschikbaar", "fuera de stock", "sin stock", "non disponibile", "terminato",
    "fora de estoque", "sem estoque", "produto indisponível", "produto esgotado", "non disponible", "en rupture", "slutsåld", "inte i lager",
    "niedostępny", "brak na stanie", "produkt niedostępny", "wyprzedane",
)
_GENERIC_OOS_PHRASES = frozenset({"out of stock", "sold out", "currently unavailable", "temporarily unavailable"})


def page_says_not_yet_available(soup: BeautifulSoup) -> bool:

    """A visible "Available soon / Notify me" call to action and nothing that can be added to a cart: the price shown is not an offer to buy."""

    # Only coming-soon / notify-me wording: generic "out of stock" and "sold out" text also appears for other variants and related products,
    # so it must not by itself override a product the markup says is in stock.
    return page_says_unavailable(soup, [p for p in NOT_YET_PHRASES if p not in _GENERIC_OOS_PHRASES])





def page_says_unavailable(soup: BeautifulSoup, phrases: Iterable[str]) -> bool:

    """Out-of-stock wording is visible AND nothing on the page can be added to a cart."""

    phrases = list(phrases)

    if not visible_text_contains(soup, phrases):

        return False

    return not has_active_purchase_control(soup)



_STATUS_FIELD_RE = re.compile(r'"marketingStatus"\s*:\s*"(temporarily unavailable|discontinued|out of stock|sold out|end of life|unavailable)"', re.I)
_INVENTORY_META_ZERO_RE = re.compile(r'<meta\s+name=["\']inventory["\']\s+content=["\']0["\']', re.I)


def data_says_unavailable(html: str) -> bool:
    """A store's OWN status field (Lenovo: `"marketingStatus":"Temporarily Unavailable"` together with `<meta name="inventory" content="0">`) says the product cannot be bought,
    while the page's static schema.org block still says InStock (it is written once and never updated). Needs a non-empty status value; a null one says nothing."""
    if not html:
        return False
    return bool(_STATUS_FIELD_RE.search(html)) and bool(_INVENTORY_META_ZERO_RE.search(html))


def stock_badge_says_unavailable(soup: BeautifulSoup) -> bool:
    badges = soup.select("[data-automation-id='out-of-stock'], [data-testid='out-of-stock'], .out-of-stock")
    return (any(el.get_text(strip=True) and not _is_hidden(el) and not _hidden_in_ancestry(el) for el in badges)
            and not has_active_purchase_control(soup))


def product_stock_soup(html: str) -> BeautifulSoup:
    from app.scraper.price_sanitizer import strip_related_containers

    return strip_related_containers(BeautifulSoup(html, "html.parser"))


def location_stock_pending(html: str) -> bool:
    if "js-how-to-get-it" not in html:
        return False
    soup = BeautifulSoup(html, "lxml")
    return any(not _is_hidden(section) and not _hidden_in_ancestry(section)
               and visible_text_contains(section, ("checking availability", "check delivery and in-stock availability"))
               for section in soup.select(".js-how-to-get-it"))


def pending_stock_detail(html: str) -> str | None:
    if location_stock_pending(html):
        return "location_stock_pending"
    if "disableCartBtn" in html and "add-pincode-header-prompt" in html:
        soup = BeautifulSoup(html, "lxml")
        prompt = soup.select_one(".add-pincode-header-prompt")
        panel = soup.select_one(".cp-product-details .pd-action")
        if (prompt and panel and visible_text_contains(prompt, ("update pincode",))
                and panel.select_one("button.pdp-add-to-cart.disableCartBtn") and panel.select_one("button.disableBuyNow")
                and not visible_text_contains(panel, ("out of stock", "sold out", "notify me", "currently unavailable"))):
            return "location_stock_pending"
    if "continueButton" in html and "product-selection-" in html:
        soup = BeautifulSoup(html, "lxml")
        if soup.select_one('button[data-autom="continueButton"][disabled]'):
            choices = soup.select('input[type="radio"][name][data-trigger-id^="product-selection-"]')
            groups = {el["name"] for el in choices}
            selected = {el["name"] for el in choices if el.has_attr("checked") or el.get("aria-checked") == "true"}
            if groups - selected:
                return "configuration_required"
    if "pdp-product-actions-" in html:
        soup = BeautifulSoup(html, "lxml")
        panels = soup.select('section[aria-label="Product purchase actions"]')
        if any(panel.select_one('[role="status"][data-test-id="loader"]') for panel in panels):
            if not any(has_active_purchase_control(panel) for panel in panels):
                return "purchase_controls_loading"
    return None


def oura_retail_partner_market(html: str) -> str | None:
    """Market named in Oura's disabled direct-purchase panel, independent of partner inventory."""
    if "blocked-add-to-cart-message" not in html:
        return None
    soup = BeautifulSoup(html, "lxml")
    for panel in soup.select('[data-cy$="product-options-panel"]'):
        message = panel.select_one('[data-cy="blocked-add-to-cart-message"]')
        button = panel.select_one('button[data-cy="add-to-cart-button"]')
        if not message or not message.select_one("a[href]") or not button:
            continue
        if not button.has_attr("disabled") and button.get("aria-disabled") != "true":
            continue
        if not visible_text_contains(message, ["available in "]) or has_active_purchase_control(panel):
            continue
        match = re.match(r"Available in ([^\n:]{2,60}?) at\s+", message.get_text(" ", strip=True), re.I)
        if match:
            return match.group(1)
    return None


def infer_stock_from_page(html: str):
    """True / False / None from what a shopper sees on the page, in any of the shop languages above: a visible, enabled add-to-cart control and no out-of-stock wording
    = can be bought (True); out-of-stock wording and no cart control = cannot (False); anything else = not stated (None). Used only when the markup gave no stock fact."""
    if not html or len(html) < 500:
        return None
    try:
        soup = product_stock_soup(html)
    except Exception:
        return None
    cart = has_active_purchase_control(soup)
    says_out = visible_text_contains(soup, NOT_YET_PHRASES)
    if cart and not says_out:
        return True
    if says_out and not cart:
        return False
    return None


# Explicit "you can buy it now" wording on the page (visible text only).
IN_STOCK_PHRASES = (
    "in stock", "only 1 left", "only 2 left", "only 3 left", "left in stock", "ships today", "dispatched in", "ready to ship", "usually ships",
    "auf lager", "en stock", "op voorraad", "in voorraad", "em estoque", "disponible en stock", "disponibile subito", "pronta consegna",
)


def visible_evidence_overrides_schema_out_of_stock(html: str) -> bool:
    """The markup says OutOfStock but the page itself says otherwise: a visible, enabled add-to-cart control AND explicit in-stock wording AND no out-of-stock wording anywhere in
    the visible text. Deliberately strict (measured on 43 saved out-of-stock pages: 1 right flip, 0 wrong; the looser 'cart and no out-of-stock words' rule flipped 4 truly
    out-of-stock pages), so a store whose structured data is stale (templated defaults before client-side hydration) is read by what a shopper sees, and nothing else changes."""
    if not html or len(html) < 500:
        return False
    try:
        soup = product_stock_soup(html)
    except Exception:
        return False
    return (has_active_purchase_control(soup) and visible_text_contains(soup, IN_STOCK_PHRASES)
            and not visible_text_contains(soup, NOT_YET_PHRASES))
