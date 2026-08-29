"""
PriceHound Gen 5 — Session & Cookie Vault API Router.
Endpoints to inspect, save, and delete stored session credentials for wholesale clubs.
"""

from typing import Dict, List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.services.session_vault import session_vault
from app.api.auth import get_current_user
from app.models.user import User

router = APIRouter(prefix="/vault", tags=["Session Vault"])


class SaveSessionRequest(BaseModel):
    domain: str
    cookies: Dict[str, str]
    headers: Optional[Dict[str, str]] = None
    note: Optional[str] = None


class VaultStatusResponse(BaseModel):
    success: bool
    domain: str
    message: str


@router.get("/sessions", response_model=List[Dict[str, Any]])
async def list_stored_sessions(
    _current_user: User = Depends(get_current_user),
):

    """Returns a list of all domains with active credentials stored in the Vault."""
    return session_vault.list_domains()


@router.post("/sessions", response_model=VaultStatusResponse)
async def store_session(
    payload: SaveSessionRequest,
    _current_user: User = Depends(get_current_user),
):
    """Stores session cookies and authorization headers for a login-gated domain."""
    if not payload.domain or not payload.cookies:
        raise HTTPException(status_code=400, detail="Domain and cookies are required.")
    
    session_vault.save_session(
        domain=payload.domain,
        cookies=payload.cookies,
        headers=payload.headers or {},
        note=payload.note or "Manual / Extension Input"
    )
    return VaultStatusResponse(
        success=True,
        domain=payload.domain,
        message=f"Successfully stored {len(payload.cookies)} session cookies for {payload.domain}"
    )


@router.delete("/sessions/{domain}", response_model=VaultStatusResponse)
async def delete_session(
    domain: str,
    _current_user: User = Depends(get_current_user),
):
    """Removes stored session credentials for a domain."""
    removed = session_vault.remove_session(domain)
    if not removed:
        raise HTTPException(status_code=404, detail="Domain not found in vault.")
    return VaultStatusResponse(
        success=True,
        domain=domain,
        message=f"Removed vault session for {domain}"
    )
