from datetime import datetime
from typing import Any, List, Optional, Dict
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.enums import EvidenceStatus


class EvaluationAreaBase(BaseModel):
    area_name: str
    summary_notes: str
    status: EvidenceStatus = EvidenceStatus.NEEDS_VALIDATION


class EvaluationAreaCreate(EvaluationAreaBase):
    pass


class EvaluationAreaResponse(EvaluationAreaBase):
    id: str
    candidate_id: str
    job_id: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class EvidenceReference(BaseModel):
    evidence_id: str
    source_type: str = Field(description="'resume' or 'interview'")
    source_location: Optional[str] = None
    claim: str


class RequirementEvaluation(BaseModel):
    requirement_id: str
    requirement_name: str
    category: Optional[str] = "technical_skill"
    priority: Optional[str] = "must_have"
    status: str = Field(
        description="Allowed states: VALIDATED, PARTIALLY_VALIDATED, NEEDS_VALIDATION, CLARIFICATION_REQUIRED, UNRESOLVED, NOT_EVALUATED"
    )
    resume_evidence_ids: List[str] = Field(default_factory=list)
    interview_evidence_ids: List[str] = Field(default_factory=list)
    evidence_summary: str
    interview_validation: str
    missing_aspects: List[str] = Field(default_factory=list)
    clarification_needed: bool = False
    recommended_validation_method: Optional[str] = None


class UnansweredEvaluationArea(BaseModel):
    requirement_id: str
    requirement_name: str
    reason: str
    recommended_validation_method: str


class ContradictionItem(BaseModel):
    type: str = "CLARIFICATION_REQUIRED"
    description: str
    resume_evidence_ids: List[str] = Field(default_factory=list)
    interview_evidence_ids: List[str] = Field(default_factory=list)
    clarification_question: str


class KeyEvidenceItem(BaseModel):
    claim: str
    source_type: str = Field(description="'resume' or 'interview'")
    evidence_id: str
    requirement_ids: List[str] = Field(default_factory=list)


class RecruiterNoteItem(BaseModel):
    author_type: str = "recruiter"
    note: str
    created_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())


class InterviewEvaluationReportOutput(BaseModel):
    id: Optional[str] = None
    interview_id: str
    candidate_id: str
    job_id: str
    generated_at: str = Field(default_factory=lambda: datetime.utcnow().isoformat())
    version: int = 1
    executive_summary: str
    requirement_evaluations: List[RequirementEvaluation] = Field(default_factory=list)
    validated_areas: List[str] = Field(default_factory=list)
    partially_validated_areas: List[str] = Field(default_factory=list)
    needs_validation_areas: List[str] = Field(default_factory=list)
    unresolved_areas: List[str] = Field(default_factory=list)
    not_evaluated_areas: List[str] = Field(default_factory=list)
    interview_summary: str
    key_evidence: List[KeyEvidenceItem] = Field(default_factory=list)
    clarifications_required: List[str] = Field(default_factory=list)
    contradictions: List[ContradictionItem] = Field(default_factory=list)
    unanswered_evaluation_areas: List[UnansweredEvaluationArea] = Field(default_factory=list)
    recruiter_notes: List[RecruiterNoteItem] = Field(default_factory=list)
    recruiter_decision: str = "NOT_DECIDED"
    audit_metadata: Dict[str, Any] = Field(default_factory=dict)


class AddRecruiterNoteRequest(BaseModel):
    note: str


class UpdateRecruiterDecisionRequest(BaseModel):
    decision: str = Field(description="Allowed: PROCEED, HOLD, DO_NOT_PROCEED, REQUEST_ADDITIONAL_VALIDATION")


class ReportBase(BaseModel):
    executive_summary: str
    requirements_coverage_summary: Optional[Any] = None
    key_strengths: Optional[Any] = None
    key_gaps: Optional[Any] = None
    recommended_next_steps: Optional[Any] = None


class ReportCreate(ReportBase):
    candidate_id: str
    job_id: str
    interview_id: Optional[str] = None


class ReportResponse(ReportBase):
    id: str
    candidate_id: str
    job_id: str
    interview_id: Optional[str] = None
    version: int = 1
    report_json: Optional[Any] = None
    recruiter_notes_json: Optional[Any] = None
    recruiter_decision: Optional[str] = "NOT_DECIDED"
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
