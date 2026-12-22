"""Deadlines: by when an object (and, later, a stage of it) has to be done.

A separate table rather than a column on Deal, so deadlines can grow without reshaping objects:
today every object has one deadline with progress_id NULL; a deadline for a stage visit would be
another row with progress_id set.
"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class DealDeadline(Base):
    __tablename__ = "deal_deadlines"
    __table_args__ = (
        # At most one deadline for the object as a whole.
        Index(
            "uq_deal_deadlines_object",
            "deal_id",
            unique=True,
            postgresql_where=text("progress_id IS NULL"),
            sqlite_where=text("progress_id IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), index=True)
    # NULL: the deadline of the whole object. Reserved for stage deadlines later.
    progress_id: Mapped[int | None] = mapped_column(
        ForeignKey("deal_stage_progress.id", ondelete="CASCADE"), nullable=True
    )
    due_date: Mapped[date] = mapped_column(Date)
    set_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # When the date was last set: reminders already sent before it no longer count.
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    deal: Mapped["Deal"] = relationship(back_populates="deadlines")

    def __repr__(self) -> str:
        return f"<DealDeadline {self.id} deal={self.deal_id} due={self.due_date}>"
