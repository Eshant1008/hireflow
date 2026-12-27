from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.database import get_db
from app.core.deps import Principal, require_recruiter_or_admin
from app.models.audit import AuditEvent
from app.schemas.audit import AuditEventResponse

router = APIRouter(prefix="/audit", tags=["Audit Trail"])


@router.get("/events", response_model=List[AuditEventResponse])
async def list_audit_events(
    job_id: Optional[str] = Query(None),
    candidate_id: Optional[str] = Query(None),
    actor_type: Optional[str] = Query(None),
    action: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    _user: Principal = Depends(require_recruiter_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Returns filtered system and recruiter audit events ordered by timestamp descending."""
    stmt = select(AuditEvent)

    if job_id:
        stmt = stmt.where(AuditEvent.job_id == job_id)
    if candidate_id:
        stmt = stmt.where(AuditEvent.candidate_id == candidate_id)
    if actor_type:
        stmt = stmt.where(AuditEvent.actor_type == actor_type)
    if action:
        stmt = stmt.where(AuditEvent.action == action)

    stmt = stmt.order_by(AuditEvent.timestamp.desc()).limit(limit)
    res = await db.execute(stmt)
    return list(res.scalars().all())
