"""Generate demo license codes for the Hamyar backend.

Run from the project root:
    python scripts/gen_licenses.py

Replicates scripts/gen_licenses.ts: prints HAMYR-XXXX-XXXX-XXXX codes for each
plan so they can be redeemed in the "Me" tab.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import constants, security  # noqa: E402
from app.db import db_conn, init_db  # noqa: E402

_DEMO = [
    ("plan1", 30, 2),
    ("plan2", 30, 2),
    ("plan3", 30, 1),
    ("konkur", 30, 2),
]


def _gen_code(conn) -> str:
    import secrets
    while True:
        code = f"{constants.LICENSE_CODE_PREFIX}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}-{secrets.token_hex(2).upper()}"
        if not conn.execute('SELECT 1 FROM "License" WHERE "code" = ?', (code,)).fetchone():
            return code


def main() -> None:
    os.environ.setdefault("DATABASE_URL", "sqlite:///db/hamyar.db")
    init_db()
    print("Demo license codes created:")
    with db_conn() as conn:
        for plan_type, duration, count in _DEMO:
            for _ in range(count):
                code = _gen_code(conn)
                conn.execute(
                    'INSERT INTO "License" ("id","code","planType","durationDays","status","createdAt") '
                    'VALUES (?,?,?,?,"unused",?)',
                    (security.cuid(), code, plan_type, duration, security.iso_now()),
                )
                print(f"  {code}  ({plan_type}, {duration}d)")


if __name__ == "__main__":
    main()
