from typing import List, Optional, Literal
from pydantic import BaseModel, Field

SkillCategory = Literal[
    "programming_language",
    "framework",
    "database",
    "cloud",
    "devops",
    "machine_learning",
    "frontend",
    "backend",
    "soft_skill",
    "other",
]

EvidenceTypeControlled = Literal[
    "skill",
    "experience",
    "project",
    "education",
    "certification",
    "achievement",
    "responsibility",
    "technology",
    "other",
]


class EducationRecord(BaseModel):
    degree: Optional[str] = Field(default=None, description="Degree or qualification name, e.g. B.Tech")
    field: Optional[str] = Field(default=None, description="Field of study, e.g. Computer Science")
    institution: Optional[str] = Field(default=None, description="School, college or university name")
    start_year: Optional[int] = Field(default=None, description="Explicit start year if available")
    end_year: Optional[int] = Field(default=None, description="Explicit completion/end year if available")


class WorkExperienceRecord(BaseModel):
    job_title: Optional[str] = Field(default=None, description="Role title, e.g. Backend Developer")
    company: Optional[str] = Field(default=None, description="Organization or company name")
    start_date: Optional[str] = Field(default=None, description="Explicit start date string")
    end_date: Optional[str] = Field(default=None, description="Explicit end date string or Present")
    description: Optional[str] = Field(default=None, description="Summary of responsibilities and achievements")
    technologies: List[str] = Field(default_factory=list, description="Technologies used in this role")


class ProjectRecord(BaseModel):
    name: Optional[str] = Field(default=None, description="Project title or name")
    description: Optional[str] = Field(default=None, description="Summary of project goals and implementation")
    technologies: List[str] = Field(default_factory=list, description="Technologies or tools used")
    role: Optional[str] = Field(default=None, description="Candidate role in the project")
    outcomes: List[str] = Field(default_factory=list, description="Explicit results or metrics achieved")


class SkillRecord(BaseModel):
    name: str = Field(description="Normalized skill name, e.g. Python, FastAPI")
    category: SkillCategory = Field(default="other")


class ExtractedEvidenceItem(BaseModel):
    evidence_type: EvidenceTypeControlled = Field(default="skill")
    claim: str = Field(description="Specific, clear candidate claim, e.g. Built plant disease detection system using PyTorch")
    source_text: str = Field(description="Exact verbatim quote from the resume supporting this claim")
    source_location: Optional[str] = Field(default=None, description="Section heading or page location in resume, e.g. Projects section")
    confidence: float = Field(default=0.95, ge=0.0, le=1.0, description="Extraction confidence that claim is supported by text")


class CandidateProfileOutput(BaseModel):
    name: Optional[str] = Field(default=None, description="Full candidate name if explicitly provided")
    headline: Optional[str] = Field(default=None, description="Professional headline or current title")
    professional_summary: Optional[str] = Field(default=None, description="Brief professional summary")
    location: Optional[str] = Field(default=None, description="City, country or location if explicitly provided")
    email: Optional[str] = Field(default=None, description="Email address if explicitly provided")
    phone: Optional[str] = Field(default=None, description="Phone number if explicitly provided")
    education: List[EducationRecord] = Field(default_factory=list)
    work_experience: List[WorkExperienceRecord] = Field(default_factory=list)
    projects: List[ProjectRecord] = Field(default_factory=list)
    skills: List[SkillRecord] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    achievements: List[str] = Field(default_factory=list)
    evidence: List[ExtractedEvidenceItem] = Field(default_factory=list, description="Verifiable evidence claims extracted from resume text")
