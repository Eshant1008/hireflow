from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.security import hash_session_token
from app.models.auth import User, UserSession


class Principal:
    """Represents the authenticated user (or local dev bypass principal when AUTH_ENABLED=false)."""
    def __init__(
        self,
        user_id: Optional[str],
        email: str,
        full_name: str,
        role: str,
        organization: str,
        is_dev_bypass: bool = False,
    ):
        self.id = user_id
        self.email = email
        self.full_name = full_name
        self.role = role
        self.organization = organization
        self.is_dev_bypass = is_dev_bypass


def _extract_raw_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if cookie_token and cookie_token.strip():
        return cookie_token.strip()
    return None


async def get_current_user(
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> Principal:
    if not settings.AUTH_ENABLED and not settings.is_production:
        return Principal(
            user_id="dev-local-user",
            email="dev@localhost",
            full_name="Local Development User",
            role="admin",
            organization=settings.ORGANIZATION_NAME,
            is_dev_bypass=True,
        )

    raw_token = _extract_raw_token(request)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token_hash = hash_session_token(raw_token)
    now = datetime.now(timezone.utc).replace(tzinfo=None)

    stmt = (
        select(UserSession, User)
        .join(User, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == token_hash,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > now,
            User.is_active.is_(True),
        )
    )
    res = await db.execute(stmt)
    row = res.first()
    if not row:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    _, user = row
    return Principal(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        organization=user.organization,
    )


async def require_admin(user: Principal = Depends(get_current_user)) -> Principal:
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator role required.",
        )
    return user


async def require_recruiter_or_admin(user: Principal = Depends(get_current_user)) -> Principal:
    if user.role not in {"recruiter", "admin"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Recruiter or Administrator role required.",
        )
    return user
