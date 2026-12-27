from datetime import datetime
from typing import Optional, List, Any, Union
from pydantic import BaseModel, ConfigDict, field_validator
import json
from app.schemas.enums import EvidenceStatus, EvidenceType, InterviewEvaluationStatus


class CandidateEvidenceBase(BaseModel):
    evidence_type: Union[EvidenceType, str] = EvidenceType.SKILL
    claim: str
    source_text: str
    source_location: Optional[str] = None
    page_number: Optional[int] = None
    char_start: Optional[int] = None
    char_end: Optional[int] = None
    section_name: Optional[str] = None
    extractor_name: Optional[str] = None
    confidence: float = 1.0
    job_requirement_id: Optional[str] = None
    interview_question_id: Optional[str] = None
    interview_answer_id: Optional[str] = None
    validation_status: Optional[str] = None


class CandidateEvidenceCreate(CandidateEvidenceBase):
    document_id: Optional[str] = None


class CandidateEvidenceResponse(CandidateEvidenceBase):
    id: str
    candidate_id: str
    document_id: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RequirementEvidenceLinkBase(BaseModel):
    status: EvidenceStatus = EvidenceStatus.NEEDS_VALIDATION
    interview_validation_status: Optional[Union[InterviewEvaluationStatus, str]] = None
    reasoning: str


class RequirementEvidenceLinkCreate(RequirementEvidenceLinkBase):
    job_requirement_id: str
    candidate_evidence_id: Optional[str] = None


class RequirementEvidenceLinkResponse(RequirementEvidenceLinkBase):
    id: str
    candidate_id: str
    job_requirement_id: str
    candidate_evidence_id: Optional[str] = None
    candidate_evidence: Optional[CandidateEvidenceResponse] = None
    confidence: float = 0.9
    missing_aspects_json: Optional[List[str]] = None
    validation_question: Optional[str] = None
    evidence_ids_json: Optional[List[str]] = None
    created_at: datetime
    updated_at: datetime

    @field_validator("missing_aspects_json", "evidence_ids_json", mode="before")
    @classmethod
    def _coerce_json_list(cls, value: Any) -> Optional[List[str]]:
        if value is None:
            return None
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                return parsed if isinstance(parsed, list) else [str(parsed)]
            except Exception:
                return [value] if value.strip() else []
        if isinstance(value, list):
            return [str(v) for v in value]
        return None

    @field_validator("status", mode="before")
    @classmethod
    def _coerce_legacy_status(cls, value: Any) -> EvidenceStatus:
        """Safely map any legacy DB rows where interview status leaked into resume status."""
        if isinstance(value, EvidenceStatus):
            return value
        text = str(value or "").strip()
        allowed = {e.value: e for e in EvidenceStatus}
        if text in allowed:
            return allowed[text]
        legacy_map = {
            "Clarification Required": EvidenceStatus.NEEDS_VALIDATION,
            "Validated": EvidenceStatus.EVIDENCED,
            "Partially Validated": EvidenceStatus.PARTIALLY_EVIDENCED,
            "Unresolved": EvidenceStatus.NEEDS_VALIDATION,
            "Not Evaluated": EvidenceStatus.NOT_FOUND,
        }
        return legacy_map.get(text, EvidenceStatus.NEEDS_VALIDATION)

    model_config = ConfigDict(from_attributes=True)
