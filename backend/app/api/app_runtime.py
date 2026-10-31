from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.auth import get_current_user_or_api_key
from app.models.user import User
from app.services import app_runtime

router = APIRouter()


class Heartbeat(BaseModel):
    tab: str = Field(default="tab", max_length=64)
    closing: bool = False


class RuntimeSettings(BaseModel):
    stop_when_closed: bool | None = None
    open_mode: str | None = None          # "app" (own window) or "tab" (normal browser tab)
    store_all_data: bool | None = None    # keep every scraped page and record (Settings -> Developer); off by default


@router.post("/app/heartbeat", operation_id="app_heartbeat")
async def heartbeat(body: Heartbeat, _user: User = Depends(get_current_user_or_api_key)):
    app_runtime.heartbeat(body.tab, body.closing)
    return {"ok": True}


@router.get("/app/runtime", operation_id="get_app_runtime")
async def get_runtime(_user: User = Depends(get_current_user_or_api_key)):
    return app_runtime.status()


@router.put("/app/runtime", operation_id="set_app_runtime")
async def set_runtime(body: RuntimeSettings, _user: User = Depends(get_current_user_or_api_key)):
    app_runtime.save_settings(**body.model_dump())
    return app_runtime.status()
