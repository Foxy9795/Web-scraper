import pytest
from app.services.sheets_sync import (
    credentials_exist as sheets_creds_exist,
    get_sheets_settings,
    save_sheets_settings,
    extract_spreadsheet_id
)
from app.services.drive_backup import (
    credentials_exist as drive_creds_exist,
    get_drive_settings,
    save_drive_settings
)


def test_spreadsheet_url_parser():
    url = "https://docs.google.com/spreadsheets/d/1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms/edit#gid=0"
    sheet_id = extract_spreadsheet_id(url)
    assert sheet_id == "1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgvE2upms"


def test_settings_persistence():
    saved_s = save_sheets_settings({"enabled": True, "spreadsheet_url": "https://docs.google.com/spreadsheets/d/test1234"})
    assert saved_s["enabled"] is True
    assert "test1234" in saved_s["spreadsheet_url"]

    saved_d = save_drive_settings({"enabled": True, "folder_id": "folder_abc_123"})
    assert saved_d["enabled"] is True
    assert saved_d["folder_id"] == "folder_abc_123"


@pytest.mark.asyncio
async def test_cloud_integrations_api(client, auth_headers):
    # Unauthenticated full access
    assert (await client.get("/api/v1/integrations/sheets/status")).status_code == 200
    assert (await client.get("/api/v1/integrations/drive/status")).status_code == 200

    # Sheets status authenticated
    res_s = await client.get("/api/v1/integrations/sheets/status", headers=auth_headers)
    assert res_s.status_code == 200
    assert "credentials_configured" in res_s.json()

    # Drive status authenticated
    res_d = await client.get("/api/v1/integrations/drive/status", headers=auth_headers)
    assert res_d.status_code == 200
    assert "credentials_configured" in res_d.json()
