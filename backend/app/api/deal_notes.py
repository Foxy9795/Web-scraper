"""
deal_notes.py — Crowd-Sourced Deal Notes & Shopping Tips API.

Enables human-verified community tips per listing (e.g. in-store price match reports,
expired coupon alerts, promo code verifications) with upvotes and 'Worked for me' tallies.
"""

from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.rate_limit import limiter
from app.api.auth import get_current_user
from app.models.user import User
from app.models.store_product import StoreProduct
from app.models.deal_note import DealNote, DealNoteVote

router = APIRouter(prefix="/deal-notes", tags=["Crowd-Sourced Deal Notes"])


class CreateNoteSchema(BaseModel):
    store_product_id: int
    note_type: str = "DEAL_TIP"  # "PRICE_MATCH", "COUPON_CODE", "COUPON_EXPIRED", "IN_STORE_ONLY", "DEAL_TIP"
    content: str


class VoteSchema(BaseModel):
    vote_type: str  # "upvote", "downvote", "worked_for_me"


@router.get("/listing/{store_product_id}", response_model=List[Dict[str, Any]])
@limiter.limit("60/minute")
async def get_listing_deal_notes(
    request: Request,
    store_product_id: int,
    db: AsyncSession = Depends(get_db)
):
    """Retrieve all active community deal notes for a specific store listing."""
    stmt = (
        select(DealNote)
        .where(DealNote.store_product_id == store_product_id, DealNote.is_flagged == False)
    )
    notes = (await db.execute(stmt)).scalars().all()

    output = []
    for n in notes:
        score = (n.upvotes + (n.verified_count * 2)) - n.downvotes
        output.append({
            "id": n.id,
            "store_product_id": n.store_product_id,
            "author_name": n.author_name,
            "note_type": n.note_type,
            "content": n.content,
            "upvotes": n.upvotes,
            "downvotes": n.downvotes,
            "verified_count": n.verified_count,
            "helpfulness_score": score,
            "created_at": n.created_at.isoformat() if hasattr(n.created_at, "isoformat") else str(n.created_at)
        })

    # Rank by helpfulness score descending
    output.sort(key=lambda x: x["helpfulness_score"], reverse=True)
    return output


@router.post("", status_code=status.HTTP_201_CREATED, response_model=Dict[str, Any])
@limiter.limit("20/minute")
async def create_deal_note(
    request: Request,
    req: CreateNoteSchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Post a human-verified shopping tip or price-match report for a store listing."""
    # Verify store_product exists
    listing = await db.get(StoreProduct, req.store_product_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Store listing not found.")

    clean_content = req.content.strip()
    if not clean_content:
        raise HTTPException(status_code=400, detail="Note content cannot be empty.")
    if len(clean_content) > 500:
        raise HTTPException(status_code=400, detail="Note content exceeds 500 characters.")

    author_display = current_user.full_name or (current_user.email.split("@")[0] if current_user.email else "Shopper")

    note = DealNote(
        store_product_id=req.store_product_id,
        user_id=current_user.id,
        author_name=author_display,
        note_type=req.note_type.upper().strip(),
        content=clean_content
    )
    db.add(note)
    await db.commit()
    await db.refresh(note)

    return {
        "success": True,
        "id": note.id,
        "store_product_id": note.store_product_id,
        "author_name": note.author_name,
        "note_type": note.note_type,
        "content": note.content
    }


@router.post("/{note_id}/vote", response_model=Dict[str, Any])
@limiter.limit("30/minute")
async def vote_on_deal_note(
    request: Request,
    note_id: int,
    req: VoteSchema,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Cast an upvote, downvote, or 'Worked for me' confirmation on a deal note."""
    v_type = req.vote_type.lower().strip()
    if v_type not in ("upvote", "downvote", "worked_for_me"):
        raise HTTPException(status_code=400, detail="Vote type must be 'upvote', 'downvote', or 'worked_for_me'.")

    note = await db.get(DealNote, note_id)
    if not note:
        raise HTTPException(status_code=404, detail="Deal note not found.")

    # Check if user already cast this specific vote
    stmt_v = select(DealNoteVote).where(
        DealNoteVote.note_id == note_id,
        DealNoteVote.user_id == current_user.id,
        DealNoteVote.vote_type == v_type
    )
    existing_vote = (await db.execute(stmt_v)).scalar_one_or_none()
    if existing_vote:
        return {
            "success": True,
            "message": f"You have already submitted '{v_type}' on this tip.",
            "upvotes": note.upvotes,
            "downvotes": note.downvotes,
            "verified_count": note.verified_count
        }

    # Record vote
    new_vote = DealNoteVote(note_id=note_id, user_id=current_user.id, vote_type=v_type)
    db.add(new_vote)

    if v_type == "upvote":
        note.upvotes += 1
    elif v_type == "downvote":
        note.downvotes += 1
    elif v_type == "worked_for_me":
        note.verified_count += 1

    await db.commit()
    await db.refresh(note)

    return {
        "success": True,
        "vote_type": v_type,
        "upvotes": note.upvotes,
        "downvotes": note.downvotes,
        "verified_count": note.verified_count
    }


@router.delete("/{note_id}", response_model=Dict[str, Any])
@limiter.limit("20/minute")
async def delete_deal_note(
    request: Request,
    note_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a deal note posted by the current user."""
    stmt = delete(DealNote).where(
        DealNote.id == note_id,
        (DealNote.user_id == current_user.id) | (current_user.is_admin == True)
    )
    res = await db.execute(stmt)
    await db.commit()
    if res.rowcount == 0:
        raise HTTPException(status_code=404, detail="Deal note not found or unauthorized.")
    return {"success": True, "message": "Deal note deleted."}
