"""
PriceHound Gen 5 — Session & Cookie Vault API Router.
Endpoints to inspect, save, and delete stored session credentials for wholesale clubs.
"""

from typing import Dict, List, Optional, Any
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from app.services.session_vault import session_vault
from app.api.auth import get_current_user
from app.models.user import User
from app.core.rate_limit import limiter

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
@limiter.limit("30/minute")
async def list_stored_sessions(
    request: Request,
    _current_user: User = Depends(get_current_user),
):
    """Returns a list of all domains with active credentials stored in the Vault for the authenticated user."""
    return session_vault.list_domains(user_id=_current_user.id)


@router.post("/sessions", response_model=VaultStatusResponse)
@limiter.limit("20/minute")
async def store_session(
    request: Request,
    payload: SaveSessionRequest,
    _current_user: User = Depends(get_current_user),
):
    """Stores session cookies and authorization headers for a login-gated domain for the authenticated user."""
    if not payload.domain or not payload.cookies:
        raise HTTPException(status_code=400, detail="Domain and cookies are required.")
    
    session_vault.save_session(
        domain=payload.domain,
        cookies=payload.cookies,
        headers=payload.headers or {},
        note=payload.note or "Manual / Extension Input",
        user_id=_current_user.id
    )
    return VaultStatusResponse(
        success=True,
        domain=payload.domain,
        message=f"Successfully stored {len(payload.cookies)} session cookies for {payload.domain}"
    )


@router.delete("/sessions/{domain}", response_model=VaultStatusResponse)
@limiter.limit("20/minute")
async def delete_session(
    request: Request,
    domain: str,
    _current_user: User = Depends(get_current_user),
):
    """Removes stored session credentials for a domain belonging to the authenticated user."""
    removed = session_vault.remove_session(domain, user_id=_current_user.id)
    if not removed:
        raise HTTPException(status_code=404, detail="Domain not found in vault.")
    return VaultStatusResponse(
        success=True,
        domain=domain,
        message=f"Removed vault session for {domain}"
    )

