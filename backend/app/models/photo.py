"""Photos attached to stage chat messages.

The files live on disk (settings.upload_dir), named by `file_key`; the row keeps who, when and the size.
A deleted photo is hidden from everyone, but nothing is erased: the row keeps `deleted_at` and
`deleted_by_id`, and its files move to the archive folder (what to do with the archive — #45).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class StagePhoto(Base):
    __tablename__ = "stage_photos"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("deal_stage_comments.id", ondelete="CASCADE"), index=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # A random name for the files: the photo and its thumbnail, both JPEG.
    file_key: Mapped[str] = mapped_column(String(32), unique=True)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    message: Mapped["DealStageComment"] = relationship(back_populates="photos")

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def __repr__(self) -> str:
        return f"<StagePhoto {self.id} message={self.message_id}>"
