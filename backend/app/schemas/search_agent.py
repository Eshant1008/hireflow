from typing import List, Optional
from pydantic import BaseModel, Field


class CoverageFilter(BaseModel):
    requirement: str
    status: str = Field(
        description="Allowed: VALIDATED, PARTIALLY_VALIDATED, NEEDS_VALIDATION, CLARIFICATION_REQUIRED, UNRESOLVED, NOT_EVALUATED, EVIDENCED, PARTIALLY_EVIDENCED, NOT_FOUND"
    )


class SearchPlan(BaseModel):
    query: str
    skills: List[str] = Field(default_factory=list)
    technologies: List[str] = Field(default_factory=list)
    experience_terms: List[str] = Field(default_factory=list)
    project_terms: List[str] = Field(default_factory=list)
    domains: List[str] = Field(default_factory=list)
    requirements: List[str] = Field(default_factory=list)
    excluded_terms: List[str] = Field(default_factory=list, description="Terms excluded via NOT / without / excluding")
    coverage_filters: List[CoverageFilter] = Field(default_factory=list)
    minimum_years_experience: Optional[float] = None
    location: Optional[str] = None
    education: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    evidence_source: str = Field(default="any", description="'any', 'resume', or 'interview'")
    match_mode: str = Field(default="AND", description="'AND' or 'OR'")
    retrieval_mode: str = Field(
        default="structured_deterministic",
        description="Explicitly identifies deterministic structured retrieval (no vector/embedding search configured).",
    )
    interpretation_summary: str = ""


class MatchedEvidenceItem(BaseModel):
    evidence_id: str
    claim: str
    source_type: str = Field(description="'resume' or 'interview'")
    source_location: Optional[str] = None


class MatchedCoverageItem(BaseModel):
    requirement_name: str
    status: str
    interview_validation_status: Optional[str] = None


class CandidateSearchResult(BaseModel):
    candidate_id: str
    candidate_name: str
    candidate_email: Optional[str] = None
    matched_criteria: List[str] = Field(default_factory=list)
    evidence: List[MatchedEvidenceItem] = Field(default_factory=list)
    coverage_matches: List[MatchedCoverageItem] = Field(default_factory=list)
    source_types: List[str] = Field(default_factory=list)
    match_explanation: str


class CandidateSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=1000)
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    source_filter: Optional[str] = None
    coverage_filter: Optional[str] = None
    job_id: Optional[str] = None


class CandidateSearchResponse(BaseModel):
    query: str
    search_plan: SearchPlan
    results: List[CandidateSearchResult]
    total: int
    page: int
    page_size: int


class SearchSuggestionResponse(BaseModel):
    suggestions: List[str]
