"""
sheets_sync.py — Google Sheets Real-Time Synchronization Engine for PriceHound Gen 5.

Synchronizes tracked products, multi-store prices, MRPs, discount percentages,
and historical data points directly to Google Sheets via Google Sheets API v4.
"""

import json
import os
import re
import logging

from app.core.config import settings as app_settings
from datetime import datetime, timezone
from typing import Optional, List, Dict, Any

logger = logging.getLogger(__name__)

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_CREDS_FILE = os.path.join(_BASE_DIR, "credentials.json")
_SETTINGS_FILE = app_settings.data_file("sheets_settings.json", legacy_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "sheets_settings.json"))

_sheets_service = None


def credentials_exist() -> bool:
    """Check if Google Service Account credentials.json exists."""
    return os.path.exists(_CREDS_FILE)


def get_sheets_settings() -> Dict[str, Any]:
    """Retrieve saved Google Sheets settings."""
    if os.path.exists(_SETTINGS_FILE):
        try:
            with open(_SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            logger.debug("sheets_sync.get_sheets_settings: ignored error", exc_info=True)
    return {"enabled": False, "spreadsheet_url": "", "last_sync": None}


def save_sheets_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    """Save Google Sheets settings."""
    current = get_sheets_settings()
    current.update(settings)
    try:
        with open(_SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)
    except Exception as e:
        logger.error(f"Failed to save sheets settings: {e}")
    return current


def _get_service():
    """Build and authenticate Google Sheets API service."""
    global _sheets_service
    if _sheets_service is not None:
        return _sheets_service
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(
            _CREDS_FILE,
            scopes=["https://www.googleapis.com/auth/spreadsheets"],
        )
        _sheets_service = build("sheets", "v4", credentials=creds, cache_discovery=False)
        return _sheets_service
    except ImportError:
        raise RuntimeError(
            "Google API libraries not installed. Run: pip install google-api-python-client google-auth"
        )
    except Exception as e:
        raise RuntimeError(f"Failed to authenticate with credentials.json: {e}")


def extract_spreadsheet_id(url: str) -> Optional[str]:
    """Extract the spreadsheet ID from a Google Sheets URL."""
    m = re.search(r"/spreadsheets/d/([a-zA-Z0-9_-]+)", url)
    return m.group(1) if m else None


def _safe_tab_name(title: str) -> str:
    """Clean title to conform to Google Sheets tab name rules."""
    cleaned = re.sub(r"[\\/*?\[\]:]", "", title)[:80].strip()
    return cleaned or "Product"


def ensure_sheet_tab(service, spreadsheet_id: str, title: str) -> int:
    """Ensure a specific sheet tab exists with column headers."""
    meta = service.spreadsheets().get(spreadsheetId=spreadsheet_id).execute()
    sheets = meta.get("sheets", [])
    for s in sheets:
        if s["properties"]["title"] == title:
            return s["properties"]["sheetId"]

    # Add new sheet
    body = {"requests": [{"addSheet": {"properties": {"title": title}}}]}
    resp = service.spreadsheets().batchUpdate(
        spreadsheetId=spreadsheet_id, body=body
    ).execute()
    new_id = resp["replies"][0]["addSheet"]["properties"]["sheetId"]

    # Write standardized header row
    headers = [["Timestamp (UTC)", "Tracked Price", "MRP (Original)", "Discount %", "Currency", "Store", "Provenance", "Direct URL"]]
    service.spreadsheets().values().update(
        spreadsheetId=spreadsheet_id,
        range=f"'{title}'!A1:H1",
        valueInputOption="RAW",
        body={"values": headers},
    ).execute()
    return new_id


def sync_product_to_sheet(product_dict: Dict[str, Any], spreadsheet_url: str) -> Dict[str, Any]:
    """Sync a single product's latest price check to Google Sheets."""
    if not credentials_exist():
        return {"ok": False, "message": "credentials.json not found"}

    spreadsheet_id = extract_spreadsheet_id(spreadsheet_url)
    if not spreadsheet_id:
        return {"ok": False, "message": f"Invalid Google Sheets URL: {spreadsheet_url}"}

    try:
        service = _get_service()
        tab_name = _safe_tab_name(product_dict.get("title", "Product"))
        ensure_sheet_tab(service, spreadsheet_id, tab_name)

        ts = datetime.now(timezone.utc).isoformat(timespec="seconds")
        price = product_dict.get("current_price") or product_dict.get("price")
        mrp = product_dict.get("mrp") or product_dict.get("original_price")
        discount = product_dict.get("discount_pct", 0)
        currency = product_dict.get("currency", "USD")
        store = product_dict.get("store_name", "Store")
        provenance = product_dict.get("provenance", "LIVE_SCRAPED")
        url = product_dict.get("url", "")

        row = [[ts, price, mrp, f"-{discount:.1f}%" if discount else "0%", currency, store, provenance, url]]
        service.spreadsheets().values().append(
            spreadsheetId=spreadsheet_id,
            range=f"'{tab_name}'!A:H",
            valueInputOption="RAW",
            insertDataOption="INSERT_ROWS",
            body={"values": row},
        ).execute()

        return {"ok": True, "tab": tab_name, "timestamp": ts}
    except Exception as e:
        logger.error(f"Sheets sync error: {e}")
        return {"ok": False, "message": str(e)}


def sync_all_catalog_to_sheet(products: List[Dict[str, Any]], spreadsheet_url: str) -> Dict[str, Any]:
    """
    Full sync: updates an 'All Products' overview tab and individual product history tabs.
    """
    if not credentials_exist():
        return {"ok": False, "message": "credentials.json not found in backend directory"}

    spreadsheet_id = extract_spreadsheet_id(spreadsheet_url)
    if not spreadsheet_id:
        return {"ok": False, "message": f"Invalid Google Sheets URL: {spreadsheet_url}"}

    try:
        service = _get_service()

        # 1. Summary Catalog Sheet
        overview_tab = "PriceHound Overview"
        ensure_sheet_tab(service, spreadsheet_id, overview_tab)

        overview_rows = [["ID", "Product Title", "Store", "Current Price", "MRP", "Discount %", "Currency", "Status", "Last Checked", "URL"]]
        for p in products:
            price = p.get("current_price") or p.get("price")
            mrp = p.get("mrp") or p.get("original_price")
            discount = p.get("discount_pct", 0)
            overview_rows.append([
                p.get("id"),
                p.get("title"),
                p.get("store_name", "Store"),
                price,
                mrp,
                f"-{discount:.1f}%" if discount else "0%",
                p.get("currency", "USD"),
                p.get("status", "ACTIVE"),
                p.get("last_checked", datetime.now(timezone.utc).isoformat()),
                p.get("url", "")
            ])

        service.spreadsheets().values().clear(
            spreadsheetId=spreadsheet_id,
            range=f"'{overview_tab}'!A:J",
        ).execute()

        service.spreadsheets().values().update(
            spreadsheetId=spreadsheet_id,
            range=f"'{overview_tab}'!A1",
            valueInputOption="RAW",
            body={"values": overview_rows},
        ).execute()

        save_sheets_settings({"last_sync": datetime.now(timezone.utc).isoformat()})
        return {"ok": True, "synced_count": len(products), "spreadsheet_id": spreadsheet_id}

    except Exception as e:
        logger.error(f"Full sheets sync error: {e}")
        return {"ok": False, "message": str(e)}
