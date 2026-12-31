"""Education: placement quiz, study progress and a brewery's own lessons.

What a person has learned belongs to the person (``account_id``) and follows them to every
brewery they open. Lessons a brewery writes, and the skills it signs off, belong to the brewery
(``owner_id``).
"""

import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from brewing_api.domain.common import UuidTimestampMixin
from brewing_api.platform.database import Base


class PlacementResult(UuidTimestampMixin, Base):
    """One completed placement quiz: the answers given and where they place the brewer."""

    __tablename__ = "education_placements"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The person who took it. Null only if a brewery had no sign-in when this was added.
    account_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    quiz_version: Mapped[str] = mapped_column(String(40), nullable=False)
    answers: Mapped[dict] = mapped_column(JSON, nullable=False)
    topic_results: Mapped[list] = mapped_column(JSON, nullable=False)
    overall_level: Mapped[str] = mapped_column(String(20), nullable=False)


class AcademyTest(UuidTimestampMixin, Base):
    """One finished lesson check, module test, course exam or review round."""

    __tablename__ = "academy_tests"

    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    kind: Mapped[str] = mapped_column(String(12), nullable=False)
    # The lesson or module id; "course" for the exam and "review" for a review round.
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    # The lesson's revision when it was taken, so a later change can be pointed out.
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    correct: Mapped[int] = mapped_column(Integer, nullable=False)
    out_of: Mapped[int] = mapped_column(Integer, nullable=False)
    passed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    # Module id -> [correct, asked].
    by_module: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # [correct, asked] for questions last seen a week or more before: what was remembered.
    remembered: Mapped[list] = mapped_column(JSON, default=list, nullable=False)


class AcademyCard(UuidTimestampMixin, Base):
    """When a person should see a question again (spaced review)."""

    __tablename__ = "academy_cards"
    __table_args__ = (UniqueConstraint("account_id", "question_id"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    question_id: Mapped[str] = mapped_column(String(80), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # Right answers in a row, each after its waiting time; sets how long until the next one.
    streak: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    answered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class AcademyLesson(UuidTimestampMixin, Base):
    """A lesson the brewery added itself, such as a new hop product or a house procedure."""

    __tablename__ = "academy_lessons"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    module_id: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    source_title: Mapped[str | None] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(String(500))
    # [{number, prompt, options, answer, explanation}]; options[answer] is right.
    questions: Mapped[list] = mapped_column(JSON, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SkillSignOff(UuidTimestampMixin, Base):
    """Someone saw a person show a skill in this brewery. Withdrawn ones are kept as a record."""

    __tablename__ = "academy_sign_offs"
    __table_args__ = (
        Index(
            "uq_academy_sign_offs_standing",
            "owner_id",
            "account_id",
            "skill_id",
            unique=True,
            postgresql_where=text("withdrawn_at IS NULL"),
            sqlite_where=text("withdrawn_at IS NULL"),
        ),
    )

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    skill_id: Mapped[str] = mapped_column(String(80), nullable=False)
    shown_on: Mapped[date] = mapped_column(Date, nullable=False)
    note: Mapped[str | None] = mapped_column(String(500))
    signer_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="SET NULL")
    )
    # The name at the time, so the record still says who signed it later.
    signed_by: Mapped[str] = mapped_column(String(120), nullable=False)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_by: Mapped[str | None] = mapped_column(String(120))
