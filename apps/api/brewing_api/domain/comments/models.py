import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from brewing_api.domain.common import UuidTimestampMixin
from brewing_api.platform.database import Base


class Comment(UuidTimestampMixin, Base):
    """What someone wrote about one screen: a recipe, a batch, or the app itself."""

    __tablename__ = "comments"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="SET NULL")
    )
    # The name at the time, so the comment still says who wrote it later.
    author: Mapped[str] = mapped_column(String(120), nullable=False)
    # The screen's address inside the app, and its heading.
    page: Mapped[str] = mapped_column(String(200), nullable=False)
    page_title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    done_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
