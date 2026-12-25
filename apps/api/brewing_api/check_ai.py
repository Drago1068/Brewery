"""Check the AI key with one tiny real question (a fraction of a cent).

    python -m brewing_api.check_ai

Prints one line and exits 0 when the key works, 1 when it does not.
"""

from __future__ import annotations

import sys

from pydantic import BaseModel

from brewing_api.application.ai_client import get_ai_client
from brewing_api.application.errors import DomainError
from brewing_api.platform.config import get_settings


class Check(BaseModel):
    main_grain: str


def main() -> int:
    try:
        client = get_ai_client(get_settings(), "AI")
        client.ask("Answer briefly.", "Which grain is most beer made from?", Check, "check")
    except DomainError as exc:
        if exc.code in ("AI_KEY_REJECTED", "AI_REVIEW_OFF"):
            print(f"AI key: NOT WORKING. {exc}")
        else:
            print(f"AI key: NOT CONFIRMED. {exc}")
        return 1
    print(f"AI key: WORKS (answers come from {client.model})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
