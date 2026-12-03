"""Notification model вЂ” in-app alerts about process objects, mirrored to Telegram."""

import enum
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class NotificationType(str, enum.Enum):
    # Stored as a plain string (no database enum), so adding a kind needs no migration.
    REMINDER = "reminder"
    DEADLINE_SOON = "deadline_soon"
    DEADLINE_OVERDUE = "deadline_overdue"
    DEADLINE_REQUEST = "deadline_request"
    DEADLINE_REQUEST_DECIDED = "deadline_request_decided"
    STAGE_REPLY = "stage_reply"
    STAGE_MENTION = "stage_mention"


# Kinds that ask for an action: they stay unread (in В«РђРєС‚РёРІРЅС–В») until the action is taken,
# whatever the user opens or marks; the service that takes it marks them read (see resolve_action).
ACTION_TYPES: frozenset[NotificationType] = frozenset({NotificationType.DEADLINE_REQUEST})


class Notification(Base):
    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    type: Mapped[NotificationType] = mapped_column(Enum(NotificationType, native_enum=False, length=50))
    title: Mapped[str] = mapped_column(String(255))
    message: Mapped[str] = mapped_column(Text)
    is_read: Mapped[bool] = mapped_column(Boolean, default=False)
    deal_id: Mapped[int | None] = mapped_column(ForeignKey("deals.id", ondelete="CASCADE"), nullable=True)
    # The stage visit the notification is about, so the app can open that stage.
    progress_id: Mapped[int | None] = mapped_column(
        ForeignKey("deal_stage_progress.id", ondelete="SET NULL"), nullable=True
    )
    # The stage message the notification is about, so the app can highlight it.
    message_id: Mapped[int | None] = mapped_column(
        ForeignKey("deal_stage_comments.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relationships
    user: Mapped["User"] = relationship(back_populates="notifications")

    def __repr__(self) -> str:
        return f"<Notification {self.id} user={self.user_id} type={self.type.value}>"
