from datetime import datetime, timedelta, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import Principal, get_current_user, require_admin, _extract_raw_token
from app.core.security import generate_session_token, hash_password, hash_session_token, verify_password
from app.models.audit import AuditEvent
from app.models.auth import User, UserSession
from app.schemas.auth import (
    AuthSessionResponse,
    AuthStatusResponse,
    BootstrapAdminRequest,
    CreateUserRequest,
    LoginRequest,
    UserResponse,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _set_session_cookie(response: Response, raw_token: str, expires_at: datetime) -> None:
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        secure=settings.SESSION_COOKIE_SECURE or settings.is_production,
        samesite="lax",
        expires=expires_at.replace(tzinfo=timezone.utc),
        path="/",
    )


@router.get("/status", response_model=AuthStatusResponse)
async def get_auth_status(request: Request, db: AsyncSession = Depends(get_db)):
    """Public auth discovery endpoint used by frontend login shell."""
    user_count = (await db.execute(select(func.count(User.id)))).scalar() or 0
    bootstrap_required = settings.AUTH_ENABLED and (user_count == 0)

    current_user_resp = None
    authenticated = False
    if not settings.AUTH_ENABLED and not settings.is_production:
        authenticated = True
    else:
        raw_token = _extract_raw_token(request)
        if raw_token:
            now = _utcnow()
            res = await db.execute(
                select(UserSession, User)
                .join(User, UserSession.user_id == User.id)
                .where(
                    UserSession.token_hash == hash_session_token(raw_token),
                    UserSession.revoked_at.is_(None),
                    UserSession.expires_at > now,
                    User.is_active.is_(True),
                )
            )
            row = res.first()
            if row:
                authenticated = True
                current_user_resp = UserResponse.model_validate(row[1])

    return AuthStatusResponse(
        auth_enabled=settings.AUTH_ENABLED,
        bootstrap_required=bootstrap_required,
        authenticated=authenticated,
        organization=settings.ORGANIZATION_NAME,
        user=current_user_resp,
    )


@router.post("/bootstrap", response_model=AuthSessionResponse, status_code=status.HTTP_201_CREATED)
async def bootstrap_first_admin(
    payload: BootstrapAdminRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
):
    """
    One-time initial admin creation. Disabled automatically as soon as ANY user exists.
    Prevents unrestricted public signup.
    """
    user_count = (await db.execute(select(func.count(User.id)))).scalar() or 0
    if user_count > 0:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Initial administrator already exists. Use /auth/login or ask an admin to provision your account.",
        )

    user = User(
        email=payload.email.lower().strip(),
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="admin",
        organization=settings.ORGANIZATION_NAME,
        is_active=True,
    )
    db.add(user)
    await db.flush()

    raw_token, token_hash = generate_session_token()
    expires_at = _utcnow() + timedelta(hours=settings.SESSION_TTL_HOURS)
    db.add(UserSession(user_id=user.id, token_hash=token_hash, expires_at=expires_at))
    db.add(AuditEvent(actor_type="system", actor_id=user.id, action="ADMIN_BOOTSTRAPPED", details={"role": "admin"}))
    await db.commit()
    await db.refresh(user)

    _set_session_cookie(response, raw_token, expires_at)
    return AuthSessionResponse(
        access_token=raw_token,
        expires_at=expires_at,
        user=UserResponse.model_validate(user),
    )


@router.post("/login", response_model=AuthSessionResponse)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    email = payload.email.lower().strip()
    res = await db.execute(select(User).where(User.email == email))
    user = res.scalar_one_or_none()

    if not user or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    raw_token, token_hash = generate_session_token()
    expires_at = _utcnow() + timedelta(hours=settings.SESSION_TTL_HOURS)
    db.add(UserSession(user_id=user.id, token_hash=token_hash, expires_at=expires_at))
    db.add(AuditEvent(actor_type="recruiter", actor_id=user.id, action="USER_LOGIN", details={"role": user.role}))
    await db.commit()

    _set_session_cookie(response, raw_token, expires_at)
    return AuthSessionResponse(
        access_token=raw_token,
        expires_at=expires_at,
        user=UserResponse.model_validate(user),
    )


@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    raw_token = _extract_raw_token(request)
    if raw_token:
        res = await db.execute(
            select(UserSession).where(UserSession.token_hash == hash_session_token(raw_token))
        )
        sess = res.scalar_one_or_none()
        if sess and not sess.revoked_at:
            sess.revoked_at = _utcnow()
            db.add(AuditEvent(actor_type="recruiter", actor_id=sess.user_id, action="USER_LOGOUT", details={}))
            await db.commit()
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    return {"message": "Logged out successfully."}


@router.get("/me", response_model=UserResponse)
async def get_me(principal: Principal = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    if principal.is_dev_bypass:
        return UserResponse(
            id="dev-local-user",
            email=principal.email,
            full_name=principal.full_name,
            role=principal.role,
            organization=principal.organization,
            is_active=True,
            created_at=_utcnow(),
        )
    res = await db.execute(select(User).where(User.id == principal.id))
    user = res.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")
    return UserResponse.model_validate(user)


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    payload: CreateUserRequest,
    admin: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    """Admin-only controlled user provisioning."""
    email = payload.email.lower().strip()
    existing = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=409, detail="User with this email already exists.")

    user = User(
        email=email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role=payload.role,
        organization=settings.ORGANIZATION_NAME,
        is_active=True,
    )
    db.add(user)
    await db.flush()
    db.add(
        AuditEvent(
            actor_type="recruiter",
            actor_id=admin.id,
            action="USER_PROVISIONED",
            details={"created_user_id": user.id, "role": user.role},
        )
    )
    await db.commit()
    await db.refresh(user)
    return UserResponse.model_validate(user)


@router.get("/users", response_model=List[UserResponse])
async def list_users(
    _admin: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    res = await db.execute(select(User).order_by(User.created_at.desc()))
    return [UserResponse.model_validate(u) for u in res.scalars().all()]
