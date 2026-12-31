import uuid
from datetime import datetime

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    false,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from brewing_api.domain.common import UuidTimestampMixin
from brewing_api.platform.database import Base


class User(UuidTimestampMixin, Base):
    """One brewery: every ``owner_id`` points here, so breweries never share rows.

    People sign in with an ``Account`` and open the breweries they are a ``BreweryMember`` of.
    The table keeps its old name because it began as the single sign-in.
    """

    __tablename__ = "users"

    # A fixed handle for command-line tools such as import_beersmith --user; not a sign-in name.
    username: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    # Unused since accounts took over sign-in; kept so migration 0030 can be undone.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # Shown in the app instead of "Brewing Platform"; null keeps the default.
    brewery_name: Mapped[str | None] = mapped_column(String(60))
    # PNG bytes, loaded only when the logo itself is asked for; the version changes with them.
    brewery_logo: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    brewery_logo_version: Mapped[str | None] = mapped_column(String(16))
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)


class Account(UuidTimestampMixin, Base):
    """A person who signs in."""

    __tablename__ = "accounts"

    username: Mapped[str] = mapped_column(String(120), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(120))
    # May add breweries and sign-ins.
    is_admin: Mapped[bool] = mapped_column(default=False, nullable=False)
    # Looks and comments, but changes nothing else: see presentation/dependencies.py.
    is_reviewer: Mapped[bool] = mapped_column(default=False, server_default=false(), nullable=False)
    # May confirm that someone else has shown an Academy skill. The Admin always can.
    can_sign_off: Mapped[bool] = mapped_column(
        default=False, server_default=false(), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)
    # Opened again at the next sign-in.
    last_brewery_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )


# Phones capitalize the first letter, so "Brewer" and "brewer" are the same sign-in name.
Index("uq_accounts_username_lower", func.lower(Account.username), unique=True)


class BreweryMember(UuidTimestampMixin, Base):
    __tablename__ = "brewery_members"
    __table_args__ = (UniqueConstraint("account_id", "brewery_id"),)

    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    brewery_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )


class AuthSession(UuidTimestampMixin, Base):
    __tablename__ = "auth_sessions"

    account_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("accounts.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The brewery that is open in this session.
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    csrf_token_hash: Mapped[str | None] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
