from datetime import datetime, timezone
from typing import Optional, List
from sqlalchemy import Integer, String, Boolean, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.models.base import Base, TimestampMixin, utc_now


class DealNote(Base, TimestampMixin):
    __tablename__ = "deal_notes"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    store_product_id: Mapped[int] = mapped_column(ForeignKey("store_products.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    author_name: Mapped[str] = mapped_column(String(100), default="Shopper", nullable=False)
    note_type: Mapped[str] = mapped_column(String(32), default="DEAL_TIP", nullable=False)
    # Types: "PRICE_MATCH", "COUPON_CODE", "COUPON_EXPIRED", "IN_STORE_ONLY", "DEAL_TIP"
    content: Mapped[str] = mapped_column(String(500), nullable=False)
    upvotes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    downvotes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    verified_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # "worked for me"
    is_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Relationships
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
    store_product: Mapped["StoreProduct"] = relationship("StoreProduct", foreign_keys=[store_product_id])
    votes: Mapped[List["DealNoteVote"]] = relationship("DealNoteVote", back_populates="note", cascade="all, delete-orphan")


class DealNoteVote(Base):
    __tablename__ = "deal_note_votes"
    __table_args__ = (
        UniqueConstraint("note_id", "user_id", "vote_type", name="uq_note_user_vote"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("deal_notes.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    vote_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "upvote", "downvote", "worked_for_me"
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    # Relationships
    note: Mapped["DealNote"] = relationship("DealNote", back_populates="votes")
    user: Mapped["User"] = relationship("User", foreign_keys=[user_id])
