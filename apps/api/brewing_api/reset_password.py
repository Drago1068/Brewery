"""Set a new password for someone who can't sign in.

Usage (on the NAS, in the brewery folder):

    docker compose exec api python -m brewing_api.reset_password

It lists the sign-in names, then asks which one and for the new password.
"""

import getpass
import sys

from sqlalchemy import delete, select

from brewing_api.application.auth import find_account, password_hash
from brewing_api.domain import model_registry  # noqa: F401
from brewing_api.domain.identity.models import Account, AuthSession
from brewing_api.platform.database import SessionLocal

MIN_LENGTH = 12


def main() -> int:
    with SessionLocal() as db:
        names = db.scalars(select(Account.username).order_by(Account.created_at)).all()
        print("Sign-in names: " + ", ".join(names))
        account = find_account(db, input("Which one? "))
        if account is None:
            print("There is no sign-in with that name.", file=sys.stderr)
            return 2
        password = getpass.getpass(f"New password (at least {MIN_LENGTH} characters): ")
        if len(password) < MIN_LENGTH:
            print("That password is too short. Nothing changed.", file=sys.stderr)
            return 2
        account.password_hash = password_hash.hash(password)
        account.is_active = True
        db.execute(delete(AuthSession).where(AuthSession.account_id == account.id))
        db.commit()
        print(f"Password changed for {account.username}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
