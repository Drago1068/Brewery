"""AI reviews: judge a recipe as another style, and follow-up questions.

Revision ID: 0038_ai_review_chat
Revises: 0037_skill_sign_offs
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0038_ai_review_chat"
down_revision: str | None = "0037_skill_sign_offs"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("ai_reviews", sa.Column("what_if_style", sa.String(160)))
    op.create_table(
        "ai_review_messages",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "review_id",
            sa.Uuid(),
            sa.ForeignKey("ai_reviews.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("model", sa.String(80), nullable=False),
        sa.Column("question", sa.String(1000), nullable=False),
        sa.Column("answer", sa.JSON(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_ai_review_messages_owner_id", "ai_review_messages", ["owner_id"])
    op.create_index("ix_ai_review_messages_review_id", "ai_review_messages", ["review_id"])


def downgrade() -> None:
    op.drop_table("ai_review_messages")
    op.drop_column("ai_reviews", "what_if_style")
