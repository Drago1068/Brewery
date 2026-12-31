"""Academy skill sign-offs, and who may give them.

Revision ID: 0037_skill_sign_offs
Revises: 0036_reviewers_comments
Create Date: 2026-12-31
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037_skill_sign_offs"
down_revision: str | None = "0036_reviewers_comments"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "accounts",
        sa.Column("can_sign_off", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.create_table(
        "academy_sign_offs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "owner_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("skill_id", sa.String(80), nullable=False),
        sa.Column("shown_on", sa.Date(), nullable=False),
        sa.Column("note", sa.String(500)),
        sa.Column("signer_id", sa.Uuid(), sa.ForeignKey("accounts.id", ondelete="SET NULL")),
        sa.Column("signed_by", sa.String(120), nullable=False),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
        sa.Column("withdrawn_by", sa.String(120)),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_academy_sign_offs_account_id", "academy_sign_offs", ["account_id"])
    # One standing sign-off per person and skill in a brewery; withdrawn ones may pile up.
    op.create_index(
        "uq_academy_sign_offs_standing",
        "academy_sign_offs",
        ["owner_id", "account_id", "skill_id"],
        unique=True,
        postgresql_where=sa.text("withdrawn_at IS NULL"),
        sqlite_where=sa.text("withdrawn_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("academy_sign_offs")
    op.drop_column("accounts", "can_sign_off")
