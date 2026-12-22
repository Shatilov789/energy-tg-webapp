"""Requests to move a deadline: a worker proposes a date and a reason, an admin approves or declines."""

import enum
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class DeadlineRequestStatus(str, enum.Enum):
    PENDING = "pending"
    APPROVED = "approved"
    DECLINED = "declined"


class DeadlineChangeRequest(Base):
    __tablename__ = "deadline_change_requests"
    __table_args__ = (
        # One open request per deadline at a time.
        Index(
            "uq_deadline_change_requests_pending",
            "deadline_id",
            unique=True,
            postgresql_where=text("status = 'pending'"),
            sqlite_where=text("status = 'pending'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    deal_id: Mapped[int] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), index=True)
    # The deadline asked to move: the object's today, a stage's later.
    deadline_id: Mapped[int] = mapped_column(ForeignKey("deal_deadlines.id", ondelete="CASCADE"))
    requested_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    proposed_due_date: Mapped[date] = mapped_column(Date)
    reason: Mapped[str] = mapped_column(Text)
    # Stored as the enum value; no database enum, so a new status needs no migration.
    status: Mapped[str] = mapped_column(String(20), default=DeadlineRequestStatus.PENDING.value)
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # Why the admin declined; required for a decline, empty for an approval.
    decision_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    deal: Mapped["Deal"] = relationship(back_populates="deadline_requests")
    deadline: Mapped["DealDeadline"] = relationship()
    requested_by: Mapped["User"] = relationship(foreign_keys=[requested_by_id])

    def __repr__(self) -> str:
        return f"<DeadlineChangeRequest {self.id} deal={self.deal_id} status={self.status}>"
