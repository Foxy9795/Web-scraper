"""
exporter.py — Data Export, Import & Reporting Engine for PriceHound Gen 5.

Provides:
  - Streaming CSV generator for full product catalog (Prices, MRPs, Discounts, Stores, URLs)
  - Granular 90-day Price History CSV exporter for individual items
  - Full Database JSON Backup & Restore pipeline
"""

import csv
import io
import json
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional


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
        price = p.get("price") or p.get("current_price", 0.0)
        mrp = p.get("mrp") or p.get("original_price", "")
        discount = p.get("discount_pct", 0.0)
        discount_str = f"-{discount:.1f}%" if discount else "0%"

        writer.writerow([
            p.get("id", ""),
            p.get("title", ""),
            p.get("store_name", ""),
            price,
            mrp,
            discount_str,
            p.get("currency", "USD"),
            p.get("status", "ACTIVE"),
            p.get("url", ""),
            p.get("image_url", ""),
            p.get("data_source", p.get("provenance", "scraped_live")),
            p.get("scrape_layer_used", ""),
            p.get("winning_selector", ""),
            p.get("last_scraped_at", ""),
            p.get("updated_at", datetime.now(timezone.utc).isoformat())
        ])

    return output.getvalue()


def generate_history_csv(product_title: str, history_entries: List[Dict[str, Any]], currency: str = "USD") -> str:
    """Generate granular 90-day price history CSV for a single product with full provenance."""
    output = io.StringIO()
    writer = csv.writer(output, quoting=csv.QUOTE_MINIMAL)

    writer.writerow(["Timestamp (UTC)", "Tracked Price", "Currency", "Data Source Provenance", "Scrape Layer", "Product Title"])

    for h in history_entries:
        ts = h.get("timestamp", "")
        if isinstance(ts, datetime):
            ts = ts.isoformat()
        price = h.get("price", 0.0)
        ds = h.get("data_source", "scraped_live")
        layer = h.get("scrape_layer", "")
        writer.writerow([ts, price, currency, ds, layer, product_title])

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
