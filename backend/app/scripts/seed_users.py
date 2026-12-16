"""Create one synthetic reviewer account per role (idempotent).

Usage:  docker compose exec api python -m app.scripts.seed_users
All accounts share DEMO_USER_PASSWORD from .env. These are synthetic
identities for the demo workspace only.
"""

import os
import sys

from sqlalchemy import select

from app.audit.writer import append_event
from app.db import SessionLocal
from app.models.auth import Role, User
from app.security.passwords import hash_password

DEMO_DOMAIN = "demo.financial-guardian.example"
DEMO_USERS = [
    ("admin", "Avery Admin", "admin"),
    ("analyst", "Jordan Analyst", "analyst"),
    ("senior", "Morgan Senior", "senior_reviewer"),
    ("auditor", "Riley Auditor", "auditor"),
]


def main() -> int:
    password = os.environ.get("DEMO_USER_PASSWORD")
    if not password or password.startswith("change-me"):
        print("Set DEMO_USER_PASSWORD in .env to a real value first.", file=sys.stderr)
        return 1

    with SessionLocal() as db:
        roles = {r.name: r for r in db.scalars(select(Role))}
        for local, name, role in DEMO_USERS:
            email = f"{local}@{DEMO_DOMAIN}"
            if db.scalar(select(User).where(User.email == email)):
                print(f"exists  {email}")
                continue
            user = User(email=email, full_name=name, password_hash=hash_password(password), role_id=roles[role].id)
            db.add(user)
            db.flush()
            append_event(db, event_type="user.created", entity_type="user", entity_id=user.id,
                         payload={"email": email, "role": role, "source": "seed_users"})
            print(f"created {email} ({role})")
        db.commit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
