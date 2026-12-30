"""People who only review, and comments on any screen.

Revision ID: 0036_reviewers_comments
Revises: 0034_academy
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0036_reviewers_comments"
down_revision: str | None = "0034_academy"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("is_reviewer", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "comments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("account_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("author", sa.String(120), nullable=False),
        sa.Column("page", sa.String(200), nullable=False),
        sa.Column("page_title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("done_at", sa.DateTime(timezone=True)),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_comments_owner_id", "comments", ["owner_id"])


def downgrade() -> None:
    op.drop_table("comments")
    op.drop_column("accounts", "is_reviewer")
