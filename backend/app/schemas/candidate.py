from datetime import datetime
from typing import List, Optional, Any
from pydantic import BaseModel, ConfigDict
from app.schemas.enums import DocumentType
from app.schemas.evidence import CandidateEvidenceResponse


class CandidateDocumentBase(BaseModel):
    file_name: str
    file_path: str
    file_hash: Optional[str] = None
    document_type: DocumentType = DocumentType.RESUME
    raw_text: Optional[str] = None
    extraction_method: Optional[str] = None
    page_count: Optional[int] = None
    ocr_confidence: Optional[float] = None
    needs_manual_review: bool = False
    extractor_version: Optional[str] = None


class CandidateDocumentCreate(CandidateDocumentBase):
    pass


class CandidateDocumentResponse(CandidateDocumentBase):
    id: str
    candidate_id: str
    parsed_at: Optional[datetime] = None
    extraction_warnings: Optional[List[str]] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CandidateBase(BaseModel):
    job_id: str
    first_name: str = "Candidate"
    last_name: str = ""
    headline: Optional[str] = None
    professional_summary: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    location: Optional[str] = None
    status: str = "processed"


class CandidateCreate(CandidateBase):
    pass


class CandidateResponse(CandidateBase):
    id: str
    skills_json: Optional[Any] = None
    experience_json: Optional[Any] = None
    education_json: Optional[Any] = None
    projects_json: Optional[Any] = None
    certifications_json: Optional[Any] = None
    achievements_json: Optional[Any] = None
    created_at: datetime
    updated_at: datetime
    documents: List[CandidateDocumentResponse] = []
    evidence_items: List[CandidateEvidenceResponse] = []
    evidence_count: int = 0

    model_config = ConfigDict(from_attributes=True)
