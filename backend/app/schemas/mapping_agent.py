from typing import List, Optional, Literal
from pydantic import BaseModel, Field

EvidenceStatusExact = Literal[
    "Evidenced",
    "Partially Evidenced",
    "Needs Validation",
    "Not Found in Submitted Material",
]


class RequirementMappingResultItem(BaseModel):
    requirement_id: str = Field(description="ID of the job requirement being mapped")
    requirement_name: str = Field(description="Name/title of the requirement")
    status: EvidenceStatusExact = Field(description="Strict evidence status: Evidenced, Partially Evidenced, Needs Validation, or Not Found in Submitted Material")
    confidence: float = Field(default=0.9, ge=0.0, le=1.0, description="Confidence in mapping accuracy (NOT candidate competency)")
    reasoning_summary: str = Field(description="Concise recruiter-readable explanation grounding status strictly in submitted evidence")
    evidence_ids: List[str] = Field(default_factory=list, description="IDs of candidate evidence items supporting this mapping")
    missing_aspects: List[str] = Field(default_factory=list, description="Aspects of requirement missing or requiring verbal probe")
    validation_question: Optional[str] = Field(default=None, description="Targeted interview probe question for Needs Validation or Partially Evidenced states")


class CandidateRequirementMappingBundle(BaseModel):
    candidate_id: str
    job_id: str
    mappings: List[RequirementMappingResultItem] = Field(default_factory=list)
