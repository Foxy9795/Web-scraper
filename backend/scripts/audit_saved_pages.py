"""
Offline audit of saved PAGES (no request is sent anywhere): is the price that was stored really the page's own product price?

    python scripts/audit_saved_pages.py [--runs overnight_phase1.jsonl ...] [--ext-dir data_app/extension_pages] [--out ../docs/coverage/triage/saved_page_audit]

Two sources of pages:
  * measured pages of a coverage run (`<run>.jsonl.html/<domain>/<sha1(url)[:12]>.html`): the recorded price is checked against the saved page;
  * pages the owner's browser sent through the extension (`<data dir>/extension_pages/*.html`): the price is re-extracted with the same pipeline the
    extension uses (`ScraperCascade.extract_from_rendered_html`), then checked.
Flags (a flag is a reason to look, not a verdict):
  AD_BLOCK_ONLY      every place the price is written as page text sits inside a sponsored / related / "alternative item" block (another product's price)
  FROM_PRICE_ONLY    every place is introduced by "from" / "starting at" / "as low as" / "available for ... from" (a range or another seller's offer)
  JSONLD_DISAGREES   the page has priced Product JSON-LD, and the price is more than 1% from every offer in it
  MISSED_PRICE       the page has priced Product JSON-LD but nothing was extracted (a possible extractor gap)
Output: <out>.json (every flag with store, address and price) and <out>.md (short summary, the first 40 suspects).
"""
import argparse
import gzip
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
ROOT = BACKEND.parent

from bs4 import BeautifulSoup  # noqa: E402
from bs4.element import Tag  # noqa: E402

from app.scraper.price_sanitizer import RELATED_CONTAINER_KEYWORDS  # noqa: E402

AD_LABEL_RE = re.compile(r"^\s*(?:sponsored|advertisement|ad)\s*[ⓘi]?\s*$|alternative item|frequently bought together|customers also (?:viewed|bought)|you may also like", re.I)
FROM_RE = re.compile(r"(?:\bfrom|\bavailable for|\bstarting at|\bas low as|\bab|\bdès|\bdesde|\bda)\s*[:\-]?\s*[^\w\d]{0,3}\s*$", re.I)
_MAX_CLIMB = 6


def _money_pattern(price: float):
    whole = int(price)
    forms = {f"{whole}", f"{whole:,}"}
    return re.compile(r"(?<![\d,.])(?:" + "|".join(re.escape(f) for f in forms) + r")(?!\d)")


def _in_ad_block(node) -> bool:
    cur = node.parent
    for _ in range(_MAX_CLIMB):
        if cur is None or getattr(cur, "name", None) in ("body", "html", "main"):
            return False
        if isinstance(cur, Tag):
            attrs = " ".join([" ".join(cur.get("class", []) if isinstance(cur.get("class"), list) else [str(cur.get("class", ""))]), str(cur.get("id", ""))]).lower()
            if attrs.strip() and any(k in attrs for k in RELATED_CONTAINER_KEYWORDS):
                return True
            if any(AD_LABEL_RE.search(s) for s in cur.find_all(string=True, recursive=False)):
                return True
            for child in cur.find_all(string=AD_LABEL_RE, limit=1):
                return True
        cur = cur.parent
    return False


def product_jsonld_prices(html: str) -> list:
    """Offer prices of Product / ProductGroup JSON-LD blocks (price, lowPrice, highPrice)."""
    prices, _ = _product_offers(html)
    return prices


def _product_offers(html: str):
    """(all offer prices, number of Product nodes that carry a price). A listing page has many priced Product nodes; a product page has one."""
    prices = []
    priced_nodes = [0]

    def walk(node):
        if isinstance(node, dict):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if any(k in ("Product", "ProductGroup", "IndividualProduct") for k in kinds):
                before = len(prices)
                offers = node.get("offers")
                for o in (offers if isinstance(offers, list) else [offers]):
                    if isinstance(o, dict):
                        for key in ("price", "lowPrice", "highPrice"):
                            try:
                                v = float(str(o.get(key)).replace(",", ""))
                                if v > 0:
                                    prices.append(v)
                            except (TypeError, ValueError):
                                pass
                        specs = o.get("priceSpecification")
                        for sp in (specs if isinstance(specs, list) else [specs]):
                            if isinstance(sp, dict):
                                try:
                                    v = float(str(sp.get("price")).replace(",", ""))
                                    if v > 0:
                                        prices.append(v)
                                except (TypeError, ValueError):
                                    pass
                if len(prices) > before:
                    priced_nodes[0] += 1
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for m in re.finditer(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', html, re.S | re.I):
        try:
            walk(json.loads(m.group(1).strip()))
        except ValueError:
            continue
    return prices, priced_nodes[0]


def audit_page(html: str, price) -> list:
    """Flags for one page and the price stored for it (None = nothing was extracted)."""
    flags = []
    jsonld, priced_nodes = _product_offers(html)
    if price is None or price <= 0:
        if jsonld and priced_nodes == 1:      # one priced product on the page; many are a category / listing page, where no price is the right answer
            flags.append("MISSED_PRICE")
        return flags
    if jsonld and not any(abs(price - p) <= 0.01 * max(price, p) for p in jsonld):
        flags.append("JSONLD_DISAGREES")
    pattern = _money_pattern(price)
    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["script", "style", "noscript", "template"]):
        tag.decompose()
    occurrences = [n for n in soup.find_all(string=pattern)]
    if occurrences:
        if all(_in_ad_block(n) for n in occurrences):
            flags.append("AD_BLOCK_ONLY")
        elif all(FROM_RE.search(_preceding_text(n, pattern)) for n in occurrences):
            flags.append("FROM_PRICE_ONLY")
    return flags


def _preceding_text(node, pattern) -> str:
    """The ~40 characters before the price in the node's own text, or the end of the previous text if the price starts the node."""
    text = str(node)
    m = pattern.search(text)
    before = text[: m.start()] if m else ""
    if len(before.strip()) < 3:
        prev = node.find_previous(string=True)
        before = (str(prev) if prev is not None else "") + " " + before
    return before[-40:]


def _iter_run_pages(run_files, backend: Path):
    for name in run_files:
        path = backend / name
        if not path.exists():
            continue
        folder = Path(str(path) + ".html")
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            for page in row.get("pages", []):
                url = page.get("url")
                if not url:
                    continue
                stem = folder / row["domain"] / hashlib.sha1(url.encode()).hexdigest()[:12]
                plain, packed = stem.with_name(stem.name + ".html"), stem.with_name(stem.name + ".html.gz")
                if plain.exists():
                    yield row["domain"], url, page.get("price"), plain.read_text(encoding="utf-8", errors="replace")
                elif packed.exists():
                    with gzip.open(packed, "rt", encoding="utf-8", errors="replace") as fh:
                        yield row["domain"], url, page.get("price"), fh.read()


def _iter_extension_pages(ext_dir: Path):
    from app.scraper.cascade import ScraperCascade
    cascade = ScraperCascade()
    for f in sorted(ext_dir.glob("*.html")) if ext_dir.exists() else []:
        raw = f.read_text(encoding="utf-8", errors="replace")
        m = re.match(r"<!-- source: (\S+) -->\n", raw)
        if not m:
            continue
        url, html = m.group(1), raw[m.end():]
        data, _tag = cascade.extract_from_rendered_html(html, url)
        yield re.sub(r"^www\.", "", url.split("/")[2]), url, (data.price if data else None), html


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", nargs="*", default=["overnight_phase1.jsonl", "overnight_phase2.jsonl", "overnight_phase3.jsonl"])
    ap.add_argument("--ext-dir", default=str(BACKEND / "data_app" / "extension_pages"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "coverage" / "triage" / "saved_page_audit"))
    args = ap.parse_args()

    findings, checked = [], Counter()
    for source, pages in (("run", _iter_run_pages(args.runs, BACKEND)), ("extension", _iter_extension_pages(Path(args.ext_dir)))):
        for domain, url, price, html in pages:
            checked[source] += 1
            for flag in audit_page(html, price):
                findings.append({"source": source, "domain": domain, "url": url, "price": price, "flag": flag})
    Path(args.out + ".json").write_text(json.dumps(findings, indent=1), encoding="utf-8")
    by_flag = Counter(f["flag"] for f in findings)
    stores = sorted({f["domain"] for f in findings if f["flag"] != "MISSED_PRICE"})
    lines = [f"# Saved-page audit", "", f"Pages checked: {dict(checked)}. Flags: {dict(by_flag)}. Stores with a price flag: {len(stores)}.", "",
             "A flag is a reason to look at the page, not a verdict.", ""]
    for f in findings[:40]:
        lines.append(f"- {f['flag']}: {f['domain']} price={f['price']} {f['url'][:110]}")
    Path(args.out + ".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"checked {dict(checked)}; flags {dict(by_flag)}; written {args.out}.json/.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
