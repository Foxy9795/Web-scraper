"""
exporter.py — Data Export, Import & Reporting Engine for PriceHound Gen 5.

Provides:
  - Streaming CSV generator for full product catalog (Prices, MRPs, Discounts, Stores, URLs)
  - Granular 90-day Price History CSV exporter for individual items
  - Full Database JSON Backup & Restore pipeline
"""

import csv
import io
from datetime import datetime, timezone
from typing import List, Dict, Any


def safe_cell(value: Any) -> Any:
    """
    Neutralise spreadsheet formula injection (OWASP "CSV injection"). Titles, store names and URLs come from scraped pages, so a page can
    plant `=HYPERLINK(...)` or `@SUM(...)`; Excel / Sheets / LibreOffice would run it when the file is opened. A leading apostrophe makes the
    cell plain text. Only strings are touched: real numbers (including negative ones) stay numeric.
    """
    if isinstance(value, str) and value and (value[0] in "=+-@\t\r" or value.lstrip()[:1] in ("=", "+", "-", "@")):
        return "'" + value
    return value


def generate_products_csv(products: List[Dict[str, Any]]) -> str:
    """Generate CSV string containing all tracked products with full pricing telemetry & provenance."""
    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)

    # Standardized headers with full telemetry provenance
    headers = [
        "Product ID",
        "Title",
        "Store Name",
        "Current Price",
        "MRP (Original)",
        "Discount %",
        "Currency",
        "Status",
        "Direct Product URL",
        "Image CDN URL",
        "Data Source Provenance",
        "Scrape Layer Used",
        "Winning Selector",
        "Last Scraped At",
        "Last Updated"
    ]
    writer.writerow(headers)

    for p in products:
        price = p.get("price") if p.get("price") is not None else p.get("current_price")
        price = "" if price is None else price   # an unknown price is blank, never 0
        mrp = p.get("mrp") or p.get("original_price", "")
        discount = p.get("discount_pct", 0.0)
        discount_str = f"-{discount:.1f}%" if discount else "0%"

        writer.writerow([
            p.get("id", ""),
            safe_cell(p.get("title", "")),
            safe_cell(p.get("store_name", "")),
            price,
            mrp,
            discount_str,
            p.get("currency", "USD"),
            p.get("status", "ACTIVE"),
            safe_cell(p.get("url", "")),
            safe_cell(p.get("image_url", "")),
            safe_cell(p.get("data_source", p.get("provenance", "scraped_live"))),
            safe_cell(p.get("scrape_layer_used", "")),
            safe_cell(p.get("winning_selector", "")),
            p.get("last_scraped_at", ""),
            p.get("updated_at", datetime.now(timezone.utc).isoformat())
        ])

    return output.getvalue()


def generate_deals_csv(deals: List[Dict[str, Any]]) -> str:
    """CSV of the current deals feed (the same rows the Deals page shows)."""
    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)
    writer.writerow(["Product ID", "Title", "Category", "Store", "Price", "Original Price", "Currency", "Discount %", "Lowest In 90 Days", "All-Time Low", "Deal Rating", "Product URL", "Data Source"])
    for d in deals:
        # A listing whose currency has no exchange rate to the display currency is exported at its own price in its own currency.
        converted = d.get("converted_price") is not None
        price = d.get("converted_price") if converted else d.get("native_price")
        original = d.get("converted_original_price") if converted else d.get("native_original_price")
        currency = d.get("display_currency", "") if converted else (d.get("native_currency") or d.get("display_currency", ""))
        writer.writerow([
            d.get("product_id", ""),
            safe_cell(d.get("product_title", "")),
            safe_cell(d.get("category") or ""),
            safe_cell(d.get("store_name", "")),
            "" if price is None else price,
            "" if original is None else original,
            currency,
            d.get("discount_percent", ""),
            bool(d.get("is_lowest_in_90_days")),
            bool(d.get("is_all_time_low")),
            safe_cell(str(d.get("deal_rating") or "")),
            safe_cell(d.get("url", "")),
            safe_cell(d.get("data_source", "")),
        ])
    return output.getvalue()


def generate_history_csv(product_title: str, history_entries: List[Dict[str, Any]], currency: str = "USD") -> str:
    """Generate granular 90-day price history CSV for a single product with full provenance."""
    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)

    writer.writerow(["Timestamp (UTC)", "Tracked Price", "Currency", "Data Source Provenance", "Scrape Layer", "Product Title", "Store"])

    for h in history_entries:
        ts = h.get("timestamp", "")
        if isinstance(ts, datetime):
            ts = ts.isoformat()
        price = h.get("price", 0.0)
        ds = h.get("data_source", "scraped_live")
        layer = h.get("scrape_layer", "")
        writer.writerow([ts, price, h.get("currency") or currency, safe_cell(ds), safe_cell(layer), safe_cell(product_title), safe_cell(h.get("store", ""))])

    return output.getvalue()


def generate_full_backup_json(products: List[Dict[str, Any]], stores: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Create complete JSON export payload."""
    return {
        "version": "5.0",
        "app": "PriceHound",
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "stats": {
            "products_count": len(products),
            "stores_count": len(stores)
        },
        "stores": stores,
        "products": products
    }
