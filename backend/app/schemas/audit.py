from datetime import datetime
from typing import Any, Optional
from pydantic import BaseModel, ConfigDict
from app.schemas.enums import ActorType


class AuditEventCreate(BaseModel):
    candidate_id: Optional[str] = None
    job_id: Optional[str] = None
    actor_type: ActorType = ActorType.SYSTEM
    actor_id: Optional[str] = None
    action: str
    details: Optional[Any] = None


class AuditEventResponse(AuditEventCreate):
    id: str
    timestamp: datetime

    model_config = ConfigDict(from_attributes=True)
