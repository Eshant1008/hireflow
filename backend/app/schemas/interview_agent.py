from typing import List, Optional
from pydantic import BaseModel, Field


class SingleQuestionOutput(BaseModel):
    requirement_index: int = Field(0, description="0-based index of the target requirement")
    job_requirement_id: Optional[str] = Field(None, description="UUID of target job requirement if available")
    question_text: str = Field(..., description="Targeted probing question to ask the candidate")
    purpose: str = Field(..., description="Recruiter purpose and key evaluation signals to listen for")
    rationale: str = Field(..., description="Grounding justification explaining why this question was generated")
    question_type: str = Field(
        "gap_validation",
        description="Type: technical_deep_dive | gap_validation | clarification | architecture_tradeoff"
    )
    priority: str = Field("HIGH", description="Priority: HIGH | MEDIUM | LOW")
    coverage_state_at_generation: str = Field(
        "NEEDS_VALIDATION",
        description="Coverage state at generation: EVIDENCED | PARTIALLY_EVIDENCED | NEEDS_VALIDATION | NOT_FOUND"
    )
    expected_evidence: str = Field(..., description="Expected candidate signals or claims to evaluate during response")
    evidence_ids: List[str] = Field(default_factory=list, description="IDs of candidate evidence items referenced")


class InterviewPlanOutput(BaseModel):
    focus_summary: str = Field(..., description="High-level strategy summary highlighting focus areas and key gap validations")
    planned_duration_minutes: int = Field(45, description="Planned duration in minutes (30, 45, or 60)")
    questions: List[SingleQuestionOutput] = Field(default_factory=list, description="Ordered list of interview questions")


class RegenerateSingleQuestionInput(BaseModel):
    custom_prompt: Optional[str] = Field(None, description="Optional custom recruiter instruction for regenerating question")


class AnswerAnalysisOutput(BaseModel):
    question_id: Optional[str] = Field(None, description="ID of question being answered")
    requirement_id: Optional[str] = Field(None, description="UUID of target job requirement")
    answer_assessment: str = Field(
        ...,
        description="Assessment: validated | partially_validated | not_validated | unclear | clarification_required"
    )
    evidence_sufficiency: str = Field(
        ...,
        description="Sufficiency: sufficient | insufficient | unclear"
    )
    confidence: float = Field(0.9, ge=0.0, le=1.0)
    supported_aspects: List[str] = Field(default_factory=list, description="Supported evidence aspects extracted from answer")
    missing_aspects: List[str] = Field(default_factory=list, description="Missing requirement aspects still needed")
    evidence_summary: str = Field(..., description="Fact-focused summary of evidence extracted from answer")
    follow_up_needed: bool = Field(..., description="True if evidence is insufficient and follow-up question is required")
    follow_up_reason: Optional[str] = Field(None, description="Reason why follow-up is or is not needed")
    suggested_follow_up: Optional[str] = Field(None, description="Targeted follow-up question if follow_up_needed is True")
    conflict_detected: bool = Field(False, description="True if answer contradicts previously submitted resume evidence")
    conflict_details: Optional[str] = Field(None, description="Details of resume vs interview contradiction")
    new_evidence_claims: List[str] = Field(default_factory=list, description="List of new concrete evidence claims to create")
