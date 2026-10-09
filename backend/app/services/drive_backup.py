"""
drive_backup.py — Google Drive Automated Cloud Backup Engine for PriceHound Gen 5.

Backs up the SQLite database and JSON catalog dumps to Google Drive.
"""

import json
import os
import io
import logging

from app.core.config import settings as app_settings
from datetime import datetime, timezone
from typing import Optional, Dict, Any

logger = logging.getLogger(__name__)

_BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_CREDS_FILE = os.path.join(_BASE_DIR, "credentials.json")
_DB_FILE = os.path.join(_BASE_DIR, "pricehound.db")
_SETTINGS_FILE = app_settings.data_file("drive_settings.json", legacy_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "drive_settings.json"))
_BACKUP_NAME = "pricehound-database-backup.sqlite3"

_drive_service = None


def credentials_exist() -> bool:
    """Check if credentials.json is present."""
    return os.path.exists(_CREDS_FILE)


def get_drive_settings() -> Dict[str, Any]:
    """Retrieve Google Drive settings."""
    if os.path.exists(_SETTINGS_FILE):
        try:
            with open(_SETTINGS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            logger.debug("drive_backup.get_drive_settings: ignored error", exc_info=True)
    return {"enabled": False, "folder_id": "", "last_backup": None}


def save_drive_settings(settings: Dict[str, Any]) -> Dict[str, Any]:
    """Save Google Drive settings."""
    current = get_drive_settings()
    current.update(settings)
    try:
        with open(_SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(current, f, indent=2)
    except Exception as e:
        logger.error(f"Failed to save drive settings: {e}")
    return current


def _get_service():
    """Build and authenticate Google Drive API service."""
    global _drive_service
    if _drive_service is not None:
        return _drive_service
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build

        creds = service_account.Credentials.from_service_account_file(
            _CREDS_FILE,
            scopes=["https://www.googleapis.com/auth/drive"],
        )
        _drive_service = build("drive", "v3", credentials=creds, cache_discovery=False)
        return _drive_service
    except ImportError:
        raise RuntimeError(
            "Google API libraries not installed. Run: pip install google-api-python-client google-auth"
        )
    except Exception as e:
        raise RuntimeError(f"Failed to authenticate with credentials.json: {e}")


def _find_existing_file(service, folder_id: str) -> Optional[str]:
    """Find ID of existing backup file in target folder."""
    q = f"name='{_BACKUP_NAME}' and '{folder_id}' in parents and trashed=false"
    resp = service.files().list(q=q, fields="files(id,name)").execute()
    files = resp.get("files", [])
    return files[0]["id"] if files else None


def backup_database_to_drive(folder_id: Optional[str] = None) -> Dict[str, Any]:
    """Upload or update pricehound.db in target Google Drive folder."""
    if not credentials_exist():
        return {"ok": False, "message": "credentials.json not found in backend directory"}

    if not folder_id:
        settings = get_drive_settings()
        folder_id = settings.get("folder_id", "").strip()

    if not folder_id:
        return {"ok": False, "message": "No Google Drive folder ID specified"}

    if not os.path.exists(_DB_FILE):
        return {"ok": False, "message": "pricehound.db not found to back up"}

    try:
        from googleapiclient.http import MediaFileUpload

        service = _get_service()
        ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        metadata = {
            "name": _BACKUP_NAME,
            "description": f"PriceHound Gen 5 SQLite Database Snapshot — {ts}",
            "mimeType": "application/x-sqlite3",
        }

        media = MediaFileUpload(_DB_FILE, mimetype="application/x-sqlite3", resumable=False)
        existing_id = _find_existing_file(service, folder_id)

        if existing_id:
            file_meta = service.files().update(
                fileId=existing_id,
                body={"description": metadata["description"]},
                media_body=media,
                fields="id,name,modifiedTime,size",
            ).execute()
        else:
            metadata["parents"] = [folder_id]
            file_meta = service.files().create(
                body=metadata,
                media_body=media,
                fields="id,name,modifiedTime,size",
            ).execute()

        save_drive_settings({"last_backup": ts})
        return {
            "ok": True,
            "file_id": file_meta.get("id"),
            "modified": file_meta.get("modifiedTime", ts),
            "size_bytes": file_meta.get("size"),
            "message": f"Successfully backed up to Drive at {ts}"
        }

    except Exception as e:
        logger.error(f"Drive backup failure: {e}")
        return {"ok": False, "message": str(e)}


def get_drive_backup_status(folder_id: Optional[str] = None) -> Dict[str, Any]:
    """Inspect backup status and remote metadata."""
    if not credentials_exist():
        return {"exists": False, "message": "credentials.json missing"}

    if not folder_id:
        settings = get_drive_settings()
        folder_id = settings.get("folder_id", "").strip()

    if not folder_id:
        return {"exists": False, "message": "No folder ID configured"}

    try:
        service = _get_service()
        existing_id = _find_existing_file(service, folder_id)
        if not existing_id:
            return {"exists": False, "message": "No existing backup found in folder"}

        meta = service.files().get(
            fileId=existing_id,
            fields="id,name,modifiedTime,size,description",
        ).execute()

        return {
            "exists": True,
            "file_id": meta.get("id"),
            "modified": meta.get("modifiedTime"),
            "size_bytes": int(meta.get("size", 0)),
            "description": meta.get("description")
        }
    except Exception as e:
        return {"exists": False, "message": str(e)}
