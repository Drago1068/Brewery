import uuid
from decimal import Decimal

from sqlalchemy import ForeignKey, Numeric, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from brewing_api.domain.common import UuidTimestampMixin
from brewing_api.platform.database import Base

RANGES = ("og", "fg", "ibu", "srm", "abv", "carbonation")


class StyleGuideline(UuidTimestampMixin, Base):
    """One style's ranges from a guide such as BJCP 2021, imported from the brewer's
    own BeerSmith data (the guide text itself is not stored)."""

    __tablename__ = "style_guidelines"
    __table_args__ = (UniqueConstraint("owner_id", "guide", "name"),)

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    guide: Mapped[str] = mapped_column(String(60), nullable=False)
    category: Mapped[str | None] = mapped_column(String(120))
    code: Mapped[str | None] = mapped_column(String(12))
    og_min: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    og_max: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    fg_min: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    fg_max: Mapped[Decimal | None] = mapped_column(Numeric(6, 4))
    ibu_min: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    ibu_max: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    srm_min: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    srm_max: Mapped[Decimal | None] = mapped_column(Numeric(7, 2))
    abv_min: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    abv_max: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    carbonation_min: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    carbonation_max: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
