import uuid

from sqlalchemy import JSON, ForeignKey, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from brewing_api.domain.common import UuidTimestampMixin
from brewing_api.platform.database import Base


class PlacementResult(UuidTimestampMixin, Base):
    """One completed placement quiz: the answers given and where they place the brewer."""

    __tablename__ = "education_placements"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    quiz_version: Mapped[str] = mapped_column(String(40), nullable=False)
    answers: Mapped[dict] = mapped_column(JSON, nullable=False)
    topic_results: Mapped[list] = mapped_column(JSON, nullable=False)
    overall_level: Mapped[str] = mapped_column(String(20), nullable=False)
