from urllib.parse import parse_qs, urlsplit


def select_shopify_variant(variants, url):
    """Prefer the requested variant. Otherwise use the first explicitly available variant."""
    if not isinstance(variants, list):
        return None
    rows = [row for row in variants if isinstance(row, dict)]
    requested = parse_qs(urlsplit(url).query, keep_blank_values=True).get("variant")
    if requested is not None:
        if len(set(requested)) != 1 or not requested[0]:
            return None
        return next((row for row in rows if row.get("id") is not None and str(row["id"]) == requested[0]), None)
    return next((row for row in rows if row.get("available") is True), rows[0] if rows else None)
