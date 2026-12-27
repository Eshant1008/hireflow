from enum import Enum


class EvidenceStatus(str, Enum):
    """Resume / submitted-material evidence states (STRICT 4-state contract)."""
    EVIDENCED = "Evidenced"
    PARTIALLY_EVIDENCED = "Partially Evidenced"
    NEEDS_VALIDATION = "Needs Validation"
    NOT_FOUND = "Not Found in Submitted Material"


class InterviewEvaluationStatus(str, Enum):
    """Interview validation & evaluation coverage states (separate from resume evidence states)."""
    VALIDATED = "Validated"
    PARTIALLY_VALIDATED = "Partially Validated"
    CLARIFICATION_REQUIRED = "Clarification Required"
    UNRESOLVED = "Unresolved"
    NOT_EVALUATED = "Not Evaluated"


class CandidateGroupName(str, Enum):
    """Evidence-based candidate cohorts (multi-label, non-scoring, non-autonomous)."""
    STRONG_RELEVANT_EVIDENCE = "Strong Relevant Evidence"
    NEEDS_VALIDATION = "Needs Validation"
    PARTIAL_REQUIREMENT_COVERAGE = "Partial Requirement Coverage"
    MISSING_INFORMATION = "Missing Information"


class RequirementImportance(str, Enum):
    MUST_HAVE = "must_have"
    NICE_TO_HAVE = "nice_to_have"
    PREFERRED = "preferred"


class RequirementCategory(str, Enum):
    TECHNICAL_SKILL = "technical_skill"
    SOFT_SKILL = "soft_skill"
    EXPERIENCE = "experience"
    EDUCATION = "education"
    CERTIFICATION = "certification"
    DOMAIN_KNOWLEDGE = "domain_knowledge"
    TOOL = "tool"
    RESPONSIBILITY = "responsibility"
    OTHER = "other"


class RequirementPriority(str, Enum):
    MUST_HAVE = "must_have"
    PREFERRED = "preferred"


class RequirementType(str, Enum):
    SKILL = "skill"
    EXPERIENCE = "experience"
    EDUCATION = "education"
    CERTIFICATION = "certification"
    RESPONSIBILITY = "responsibility"
    KNOWLEDGE = "knowledge"
    OTHER = "other"


class DocumentType(str, Enum):
    RESUME = "resume"
    PORTFOLIO = "portfolio"
    TRANSCRIPT = "transcript"
    OTHER = "other"


class EvidenceType(str, Enum):
    SKILL = "skill"
    EXPERIENCE = "experience"
    PROJECT = "project"
    EDUCATION = "education"
    CERTIFICATION = "certification"
    ACHIEVEMENT = "achievement"
    RESPONSIBILITY = "responsibility"
    TECHNOLOGY = "technology"
    RESUME_CLAIM = "resume_claim"
    WORK_EXPERIENCE = "work_experience"
    INTERVIEW_ANSWER = "interview_answer"
    OTHER = "other"


class InterviewStatus(str, Enum):
    PLANNED = "planned"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"


class ActorType(str, Enum):
    SYSTEM = "system"
    RECRUITER = "recruiter"
