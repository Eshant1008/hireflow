from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict
from app.schemas.enums import InterviewStatus
from app.schemas.interview_agent import AnswerAnalysisOutput


class InterviewAnswerBase(BaseModel):
    raw_transcript: str
    summary: Optional[str] = None
    source: str = "manual_notes"
    notes: Optional[str] = None
    assessment_json: Optional[str] = None


class InterviewAnswerCreate(InterviewAnswerBase):
    pass


class InterviewAnswerResponse(InterviewAnswerBase):
    id: str
    interview_question_id: str
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)


class InterviewQuestionBase(BaseModel):
    question_text: str
    purpose: Optional[str] = None
    rationale: Optional[str] = None
    question_type: Optional[str] = "gap_validation"
    priority: Optional[str] = "HIGH"
    coverage_state_at_generation: Optional[str] = None
    expected_evidence: Optional[str] = None
    evidence_ids_json: Optional[str] = None
    order_index: int = 0


class InterviewQuestionCreate(InterviewQuestionBase):
    job_requirement_id: Optional[str] = None
    parent_question_id: Optional[str] = None
    follow_up_depth: int = 0


class InterviewQuestionUpdate(BaseModel):
    question_text: Optional[str] = None
    purpose: Optional[str] = None
    rationale: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    order_index: Optional[int] = None


class InterviewQuestionResponse(InterviewQuestionBase):
    id: str
    interview_id: str
    job_requirement_id: Optional[str] = None
    parent_question_id: Optional[str] = None
    generated_by_ai: bool = True
    recruiter_modified: bool = False
    status: str = "UNASKED"
    follow_up_depth: int = 0
    recruiter_notes: Optional[str] = None
    answers: List[InterviewAnswerResponse] = []
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class InterviewBase(BaseModel):
    status: InterviewStatus = InterviewStatus.PLANNED
    planned_duration: int = 45
    focus_summary: Optional[str] = None
    scheduled_at: Optional[datetime] = None


class InterviewCreate(InterviewBase):
    candidate_id: str
    job_id: str


class InterviewResponse(InterviewBase):
    id: str
    candidate_id: str
    job_id: str
    generated_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    questions: List[InterviewQuestionResponse] = []
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GenerateInterviewPlanRequest(BaseModel):
    planned_duration: int = 45


class RegenerateQuestionRequest(BaseModel):
    custom_prompt: Optional[str] = None


class SubmitAnswerRequest(BaseModel):
    answer_text: str
    source: Optional[str] = "manual_notes"
    notes: Optional[str] = None


class RecruiterOverrideRequest(BaseModel):
    status: Optional[str] = None
    recruiter_notes: Optional[str] = None


class InterviewWorkspaceProgress(BaseModel):
    questions_total: int
    questions_completed: int
    requirements_validated: int
    needs_validation_count: int
    unresolved_count: int
    skipped_count: int


class SubmitAnswerResponse(BaseModel):
    answer: InterviewAnswerResponse
    analysis: AnswerAnalysisOutput
    follow_up: Optional[InterviewQuestionResponse] = None
    progress: InterviewWorkspaceProgress
