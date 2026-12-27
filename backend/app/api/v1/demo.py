from typing import Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.deps import Principal, require_admin
from app.services.demo_seed_service import seed_golden_demo_environment

router = APIRouter(prefix="/demo", tags=["Demo & System Seed"])


@router.post("/seed", status_code=status.HTTP_201_CREATED)
async def seed_golden_demo_endpoint(
    _admin: Principal = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Populates a deterministic Golden Demo dataset (3 ML Engineer candidates).
    Restricted to admin role and completely disabled when ENVIRONMENT=production.
    """
    if not settings.is_demo_allowed:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Demo seeding endpoint is disabled in this environment.",
        )
    return await seed_golden_demo_environment(db)
