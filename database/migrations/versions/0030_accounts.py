"""Accounts and brewery membership: several breweries in one app, each with its own data.

Each existing users row stays as a brewery with the same id, so nothing it owns moves. A sign-in
with the same name, password and id is made for it. The oldest one may add breweries and people.

Revision ID: 0030_accounts
Revises: 0029_brewery_name_logo
Create Date: 2026-12-23
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030_accounts"
down_revision: str | None = "0029_brewery_name_logo"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "accounts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("username", sa.String(120), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(120)),
        sa.Column("is_admin", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("last_brewery_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="SET NULL")),
    )
    op.create_index(
        "uq_accounts_username_lower", "accounts", [sa.text("lower(username)")], unique=True
    )
    op.create_table(
        "brewery_members",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "account_id",
            sa.Uuid(),
            sa.ForeignKey("accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "brewery_id", sa.Uuid(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.UniqueConstraint("account_id", "brewery_id"),
    )
    op.create_index("ix_brewery_members_account_id", "brewery_members", ["account_id"])
    op.create_index("ix_brewery_members_brewery_id", "brewery_members", ["brewery_id"])
    op.execute(
        """
        INSERT INTO accounts (id, created_at, username, password_hash, is_admin, is_active,
                              last_brewery_id)
        SELECT id, created_at, username, password_hash,
               id = (SELECT id FROM users ORDER BY created_at, id LIMIT 1), is_active, id
        FROM users
        """
    )
    op.execute(
        "INSERT INTO brewery_members (id, created_at, account_id, brewery_id) "
        "SELECT id, created_at, id, id FROM users"
    )

    op.add_column("auth_sessions", sa.Column("account_id", sa.Uuid()))
    op.execute("UPDATE auth_sessions SET account_id = user_id")
    op.alter_column("auth_sessions", "account_id", nullable=False)
    op.create_foreign_key(
        "fk_auth_sessions_account_id",
        "auth_sessions",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index("ix_auth_sessions_account_id", "auth_sessions", ["account_id"])

    op.add_column("audit_events", sa.Column("account_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_audit_events_account_id",
        "audit_events",
        "accounts",
        ["account_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_audit_events_account_id", "audit_events", ["account_id"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_account_id", "audit_events")
    op.drop_constraint("fk_audit_events_account_id", "audit_events", type_="foreignkey")
    op.drop_column("audit_events", "account_id")
    # Sessions of people without a brewery of their own would sign them in as someone else.
    op.execute("DELETE FROM auth_sessions WHERE account_id <> user_id")
    op.drop_index("ix_auth_sessions_account_id", "auth_sessions")
    op.drop_constraint("fk_auth_sessions_account_id", "auth_sessions", type_="foreignkey")
    op.drop_column("auth_sessions", "account_id")
    # A password changed since the upgrade keeps working under the original sign-in name.
    op.execute(
        "UPDATE users SET password_hash = accounts.password_hash "
        "FROM accounts WHERE accounts.id = users.id"
    )
    op.drop_table("brewery_members")
    op.drop_table("accounts")
