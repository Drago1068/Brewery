import uuid

from sqlalchemy import JSON, ForeignKey, Integer, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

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
    # Set when the brewer asked "what if this were a ...?"; the recipe keeps its own style.
    what_if_style: Mapped[str | None] = mapped_column(String(160))
    messages: Mapped[list["AiReviewMessage"]] = relationship(
        order_by="AiReviewMessage.created_at", cascade="all, delete-orphan", lazy="selectin"
    )


class AiReviewMessage(UuidTimestampMixin, Base):
    """One follow-up question about a review, with the AI's answer."""

    __tablename__ = "ai_review_messages"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    review_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("ai_reviews.id", ondelete="CASCADE"), index=True, nullable=False
    )
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    question: Mapped[str] = mapped_column(String(1000), nullable=False)
    answer: Mapped[dict] = mapped_column(JSON, nullable=False)


class BatchDiagnosis(UuidTimestampMixin, Base):
    """One AI diagnosis of a batch: what happened, why, and a drafted set of changes
    for the next version. The draft is only applied when the brewer opens it in the
    recipe editor and saves; then accepted_version_id points at the version it became."""

    __tablename__ = "batch_diagnoses"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    batch_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("lab_batches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    recipe_version_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("recipe_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    diagnosis: Mapped[dict] = mapped_column(JSON, nullable=False)
    # The proposed changes resolved against the version (ingredient ids, stored units).
    draft: Mapped[list] = mapped_column(JSON, nullable=False)
    context: Mapped[dict] = mapped_column(JSON, nullable=False)
    accepted_version_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("recipe_versions.id", ondelete="SET NULL")
    )


class RecipeIdeas(UuidTimestampMixin, Base):
    """One "what should I brew?" answer: picks from the brewer's own recipes and new
    recipes from the inventory. A new one becomes a recipe only when the brewer saves it
    in the editor; the idea then keeps that version's id."""

    __tablename__ = "recipe_ideas"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    model: Mapped[str] = mapped_column(String(80), nullable=False)
    wish: Mapped[str | None] = mapped_column(String(300))
    max_buy: Mapped[int | None] = mapped_column(Integer)
    # my_recipes (recipe ids) and new_recipes (lines in stored units, our own numbers).
    ideas: Mapped[dict] = mapped_column(JSON, nullable=False)
    context: Mapped[dict] = mapped_column(JSON, nullable=False)
