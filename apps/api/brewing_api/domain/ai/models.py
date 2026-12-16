import uuid

from sqlalchemy import JSON, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from brewing_api.domain.common import UuidTimestampMixin
from brewing_api.platform.database import Base


class AiReview(UuidTimestampMixin, Base):
    """One AI review of a recipe version. Advice only: it never changes the recipe;
    the brewer decides what goes into the next version."""

    __tablename__ = "ai_reviews"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recipe_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("recipe_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    review: Mapped[dict] = mapped_column(JSON, nullable=False)
    # What the model was shown, so a review can be audited and re-run later.
    context: Mapped[dict] = mapped_column(JSON, nullable=False)
