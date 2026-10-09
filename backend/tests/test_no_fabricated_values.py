"""
Static guard against invented values in the scraper.

An unknown price / shipping cost / seller / rating must stay unknown (None). This test parses every module under app/scraper and app/services and fails on the
patterns that produced fabricated data in earlier rounds:

  * a price-like value that falls back to a numeric literal  (`price = parsed if parsed else 49.99`, `shipping_cost=0.0 if "free" in t else 4.99`, `x or 99.99`)
  * placeholder names/titles presented as data  ("Marketplace Merchant", "Verified Product", "Tracked Product", "Amazon Multi-Variant Selection" ...)
  * hardcoded rating / review-count literals  (rating=4.5, review_count=12)

If a hit is genuinely a policy constant (a ceiling, a threshold, a retry count) add it to ALLOW with a reason; do not weaken the patterns.
"""
import ast
import re
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app"
SCAN_DIRS = [APP / "scraper", APP / "services", APP / "api"]

PRICEY = re.compile(r"(price|cost|shipping|fee|amount|mrp|rating|review)", re.I)
# literals that mean "none / zero / unit", never an invented amount
HARMLESS_NUMBERS = {0, 1, -1, 100}

PLACEHOLDERS = (
    "Marketplace Merchant",
    "Verified Product",
    "Tracked Product",
    "Amazon Multi-Variant Selection",
    "IKEA Shelf",
    "Newegg Product",
    "Standard Delivery (2",
    "Unknown Seller",
)

# (relative file, line-text fragment) -> reason. Keep this list short and honest.
ALLOW = {
    ("scraper/html_product_engine.py", "if junk in {"): "a blocklist: junk titles are REJECTED here, not produced",
    ("scraper/trust.py", "Verified Product"): "the trust gate's BLOCKLIST of placeholder titles it must reject",
    ("scraper/trust.py", "Tracked Product"): "the trust gate's BLOCKLIST of placeholder titles it must reject",
    ("scraper/trust.py", "verified product"): "the trust gate's BLOCKLIST of placeholder titles it must reject",
    ("scraper/trust.py", "tracked product"): "the trust gate's BLOCKLIST of placeholder titles it must reject",
}


def _py_files():
    for base in SCAN_DIRS:
        yield from sorted(base.rglob("*.py"))


def _is_number(node) -> bool:
    return isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool)


def _bad_number(node) -> bool:
    return _is_number(node) and node.value not in HARMLESS_NUMBERS


def _retail_looking(value) -> bool:
    """49.99, 4.99, 29.95 ...: a number that reads like a shelf price, whatever the variable is called."""
    cents = round((float(value) % 1) * 100)
    return cents in (99, 95, 49, 98)


def _target_names(node):
    if isinstance(node, ast.Name):
        return [node.id]
    if isinstance(node, ast.Attribute):
        return [node.attr]
    if isinstance(node, (ast.Tuple, ast.List)):
        return [n for el in node.elts for n in _target_names(el)]
    return []


def _fallback_literal(value, any_name=False):
    """The numeric literal a value falls back to, if the expression is `a if c else <num>`, `<num> if c else b` or `a or <num>`.
    With any_name=True only shelf-price-looking literals (x.99, x.95, x.49) count, for variables whose name does not say 'price'."""
    candidates = []
    if isinstance(value, ast.IfExp):
        candidates = [value.body, value.orelse]
    elif isinstance(value, ast.BoolOp) and isinstance(value.op, ast.Or):
        candidates = list(value.values[1:])
    for branch in candidates:
        if _bad_number(branch) and (not any_name or _retail_looking(branch.value)):
            return branch.value
    return None


def _scan(path: Path):
    return _scan_text(path.read_text(encoding="utf-8"), path.relative_to(APP).as_posix())


def _scan_text(text: str, rel: str):
    lines = text.splitlines()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    findings = []
    docstrings = set()
    for owner in ast.walk(tree):
        if isinstance(owner, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and owner.body:
            first = owner.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docstrings.add(id(first.value))

    def add(node, why):
        line = lines[node.lineno - 1].strip() if node.lineno <= len(lines) else ""
        if any(rel == f and frag in line for (f, frag) in ALLOW):
            return
        findings.append(f"{rel}:{node.lineno}: {why}: {line[:140]}")

    for node in ast.walk(tree):
        # name = <expr with numeric fallback>
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            names = [n for t in targets for n in _target_names(t)]
            value = node.value
            if value is not None:
                lit = _fallback_literal(value, any_name=not any(PRICEY.search(n) for n in names))
                if lit is not None:
                    add(node, f"price-like value falls back to the invented literal {lit}")
        # keyword argument: shipping_cost=<expr with numeric fallback>, rating=4.5
        if isinstance(node, ast.keyword) and node.arg and PRICEY.search(node.arg):
            lit = _fallback_literal(node.value)
            if lit is not None:
                add(node.value, f"'{node.arg}' falls back to the invented literal {lit}")
            if node.arg in ("rating", "review_count") and _bad_number(node.value):
                add(node.value, f"hardcoded {node.arg}={node.value.value}")
        # dict {"price": <fallback>}
        if isinstance(node, ast.Dict):
            for k, v in zip(node.keys, node.values):
                if isinstance(k, ast.Constant) and isinstance(k.value, str) and PRICEY.search(k.value):
                    lit = _fallback_literal(v)
                    if lit is not None:
                        add(v, f"'{k.value}' falls back to the invented literal {lit}")
        # placeholder strings used as data
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            value = node.value.strip()
            for ph in PLACEHOLDERS:
                if value.lower() == ph.lower() or (ph.endswith(("Product", "(2")) and value.lower().startswith(ph.lower() + " ")):
                    add(node, f"placeholder text presented as data ({ph!r})")
    return findings


def test_no_invented_values_in_the_scraper():
    findings = [f for path in _py_files() for f in _scan(path)]
    assert not findings, "Invented values found (unknown must stay None):\n  " + "\n  ".join(findings)


@pytest.mark.parametrize(
    "snippet",
    [
        "shipping_cost = 0.0 if 'free' in t else 4.99",
        "base_p = float(m.group(1)) if m else 49.99",
        "price = parsed or 99.99",
        "x = Offer(shipping_cost=0.0 if 'free' in t else 5.99)",
        "name = 'Marketplace Merchant'",
        "d = {'price': p if p else 19.99}",
        "x = Item(rating=4.5)",
    ],
)
def test_scanner_catches_the_known_bad_patterns(snippet):
    assert _scan_text(snippet + chr(10), "scraper/example.py"), snippet


@pytest.mark.parametrize(
    "snippet",
    [
        "shipping_cost = None if unknown else parsed",
        "price = parsed if parsed else None",
        "discount = 0.0 if not coupon else coupon.amount",
        "MAX_PRICE = 100000",
        "retries = 2 if slow else 3",
    ],
)
def test_scanner_leaves_honest_code_alone(snippet):
    assert not _scan_text(snippet + chr(10), "scraper/example.py"), snippet
