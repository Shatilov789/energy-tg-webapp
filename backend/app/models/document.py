"""Documents attached to stage chat messages (PDF, Word, Excel, text, ZIP…).

Unlike a photo, a document is kept exactly as it came, under its original name; the file lives on
disk (settings.upload_dir/documents), named by `file_key` and the extension.
Deleting works as for photos: hidden from everyone, the row keeps who and when, the file moves to
the archive folder (what to do with the archive — #45).
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.app.db.base import Base


class StageDocument(Base):
    __tablename__ = "stage_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("deal_stage_comments.id", ondelete="CASCADE"), index=True)
    uploaded_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    # A random name for the file on disk; the original name is only shown and given back on download.
    file_key: Mapped[str] = mapped_column(String(32), unique=True)
    file_name: Mapped[str] = mapped_column(String(255))
    # Lower case, without the dot: "pdf", "docx"… (document_files.DOCUMENT_TYPES).
    extension: Mapped[str] = mapped_column(String(8))
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deleted_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    message: Mapped["DealStageComment"] = relationship(back_populates="documents")

    @property
    def is_deleted(self) -> bool:
        return self.deleted_at is not None

    def __repr__(self) -> str:
        return f"<StageDocument {self.id} message={self.message_id}>"
