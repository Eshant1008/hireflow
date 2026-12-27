from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict
from app.schemas.enums import (
    RequirementCategory,
    RequirementPriority,
    RequirementType,
)


class ExtractedRequirement(BaseModel):
    name: str = Field(description="Concise, meaningful title for the requirement, e.g. Python Backend API Development")
    description: str = Field(description="Detailed context from the JD explaining what is required")
    category: RequirementCategory = Field(default=RequirementCategory.TECHNICAL_SKILL)
    priority: RequirementPriority = Field(default=RequirementPriority.MUST_HAVE)
    requirement_type: RequirementType = Field(default=RequirementType.SKILL)


class JobAnalysisOutput(BaseModel):
    job_title: str = Field(description="Explicit or inferred job title from the job description")
    summary: str = Field(description="Executive 2-3 sentence summary of the role and team objectives")
    requirements: List[ExtractedRequirement] = Field(default_factory=list)


class JobRequirementBase(BaseModel):
    name: str = ""
    description: Optional[str] = None
    category: RequirementCategory = RequirementCategory.TECHNICAL_SKILL
    requirement_text: str = ""
    importance: str = "must_have"
    priority: RequirementPriority = RequirementPriority.MUST_HAVE
    requirement_type: RequirementType = RequirementType.SKILL
    weight: int = 1


class JobRequirementCreate(JobRequirementBase):
    pass


class JobRequirementResponse(BaseModel):
    id: str
    job_id: str
    name: str
    description: Optional[str] = None
    category: str
    requirement_text: str
    importance: str
    priority: Optional[str] = None
    requirement_type: str
    weight: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class JobBase(BaseModel):
    title: str
    company: Optional[str] = None
    department: Optional[str] = None
    raw_description: str
    summary: Optional[str] = None
    status: str = "active"


class JobCreate(JobBase):
    requirements: Optional[List[JobRequirementCreate]] = None


class JobResponse(JobBase):
    id: str
    created_at: datetime
    updated_at: datetime
    requirements: List[JobRequirementResponse] = []

    model_config = ConfigDict(from_attributes=True)


class JobAnalyzeRequest(BaseModel):
    raw_description: Optional[str] = Field(default=None, description="Pasted raw job description text")
