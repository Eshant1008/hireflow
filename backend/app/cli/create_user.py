"""
Controlled CLI provisioning utility for creating HireFlow users without public signup.
Usage: python -m app.cli.create_user --email admin@company.com --name "Admin" --role admin
"""
import argparse
import asyncio
import getpass
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal, init_db
from app.core.security import hash_password
from app.models.auth import User


async def _create_user(email: str, full_name: str, password: str, role: str) -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        norm_email = email.lower().strip()
        existing = (await db.execute(select(User).where(User.email == norm_email))).scalar_one_or_none()
        if existing:
            raise SystemExit(f"User '{norm_email}' already exists.")
        user = User(
            email=norm_email,
            full_name=full_name.strip(),
            password_hash=hash_password(password),
            role=role,
            organization=settings.ORGANIZATION_NAME,
            is_active=True,
        )
        db.add(user)
        await db.commit()
        print(f"Created {role} user: {norm_email} (id={user.id})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Provision a HireFlow user account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--role", choices=["admin", "recruiter"], default="recruiter")
    args = parser.parse_args()
    password = getpass.getpass("Password (min 8 chars): ")
    asyncio.run(_create_user(args.email, args.name, password, args.role))


if __name__ == "__main__":
    main()
