from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.auth import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services import personal_data

router = APIRouter(prefix="/personal-data", tags=["Personal data"])


class EraseRequest(BaseModel):
    confirm: str


@router.get("/export", operation_id="export_personal_data")
async def export_data(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Everything personal that belongs to this account, as a JSON file (no secrets; tracked products and prices are public store data and are not included)."""
    payload = await personal_data.export_personal_data(db, user)
    return Response(content=personal_data.as_json_bytes(payload), media_type="application/json", headers={"Content-Disposition": 'attachment; filename="pricehound-personal-data.json"'})


@router.post("/erase", operation_id="erase_personal_data")
async def erase_data(body: EraseRequest, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    """Deletes the account's addresses, alerts, purchases, notes, digests, groups, wishlist and stored sessions and clears its webhook / Telegram / API key. Needs {"confirm": "ERASE"}."""
    if body.confirm != "ERASE":
        raise HTTPException(status_code=400, detail='Send {"confirm": "ERASE"} to erase your personal data.')
    removed = await personal_data.erase_personal_data(db, user)
    return {"erased": True, "rows_removed": removed, "kept": "the account itself, tracked products, store listings and price history",
            "not_erased": ["the daily database backups (the newest 7 still hold the old rows until they rotate out)", "the data folder's all_scraped, extension_pages, logs and image cache", "what your browser stores (localStorage, sessionStorage)"]}
