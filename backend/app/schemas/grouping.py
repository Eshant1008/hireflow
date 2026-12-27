from typing import List, Dict
from pydantic import BaseModel, Field


class CandidateGroupAssignment(BaseModel):
    candidate_id: str
    candidate_name: str
    headline: str | None = None
    groups: List[str] = Field(default_factory=list)
    reasons: Dict[str, str] = Field(default_factory=dict)
    resume_status_counts: Dict[str, int] = Field(default_factory=dict)
    interview_status_counts: Dict[str, int] = Field(default_factory=dict)
    must_have_count: int = 0
    total_requirements: int = 0
    updated_at: str | None = None


class JobCandidateGroupsResponse(BaseModel):
    job_id: str
    group_counts: Dict[str, int] = Field(default_factory=dict)
    candidates: List[CandidateGroupAssignment] = Field(default_factory=list)
    active_filter: str | None = None
    note: str = (
        "Groups reflect evidence coverage state only (multi-label, non-scoring, non-autonomous). "
        "Missing evidence never implies lack of skill."
    )
