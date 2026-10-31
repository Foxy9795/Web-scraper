from fastapi import APIRouter, Depends

from app.api.auth import get_current_user_or_api_key
from app.models.user import User
from app.services import change_feed

router = APIRouter()


@router.get("/changes", operation_id="get_change_counter")
async def get_changes(_user: User = Depends(get_current_user_or_api_key)):
    """Only a counter and the time of the last change: the dashboard re-reads its data when it moves."""
    return change_feed.version()
