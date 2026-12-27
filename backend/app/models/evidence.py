import uuid
from datetime import datetime, timezone
from typing import Optional, Any, List
from sqlalchemy import String, Text, Float, Integer, JSON, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class CandidateEvidence(Base):
    """
    First-class evidence claim extracted from a submitted document or an interview answer.
    Interview-derived evidence explicitly references its requirement, question, and answer.
    """
    __tablename__ = "candidate_evidences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), index=True, nullable=False)
    document_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("candidate_documents.id", ondelete="SET NULL"), nullable=True)
    job_requirement_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("job_requirements.id", ondelete="SET NULL"), index=True, nullable=True)
    interview_question_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("interview_questions.id", ondelete="SET NULL"), index=True, nullable=True)
    interview_answer_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("interview_answers.id", ondelete="SET NULL"), index=True, nullable=True)
    evidence_type: Mapped[str] = mapped_column(String(50), default="skill", nullable=False)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    source_text: Mapped[str] = mapped_column(Text, nullable=False)
    source_location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    page_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    char_start: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    char_end: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    section_name: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    extractor_name: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    validation_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="evidence_items")
    document: Mapped[Optional["CandidateDocument"]] = relationship("CandidateDocument", back_populates="evidence_items")
    requirement_links: Mapped[List["RequirementEvidenceLink"]] = relationship("RequirementEvidenceLink", back_populates="candidate_evidence")
    associations: Mapped[List["RequirementEvidenceAssociation"]] = relationship(
        "RequirementEvidenceAssociation",
        back_populates="candidate_evidence",
        cascade="all, delete-orphan",
    )


class RequirementEvidenceLink(Base):
    """
    Evidence Graph junction mapping a Job Requirement to Candidate Evidence claims.

    - `status` STRICTLY holds one of the 4 Resume/Material EvidenceStatus values:
      Evidenced | Partially Evidenced | Needs Validation | Not Found in Submitted Material
    - `interview_validation_status` SEPARATELY holds the InterviewEvaluationStatus value:
      Validated | Partially Validated | Clarification Required | Unresolved | Not Evaluated
    """
    __tablename__ = "requirement_evidence_links"
    __table_args__ = (
        UniqueConstraint("candidate_id", "job_requirement_id", name="uq_candidate_requirement_link"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), index=True, nullable=False)
    job_requirement_id: Mapped[str] = mapped_column(String(36), ForeignKey("job_requirements.id", ondelete="CASCADE"), index=True, nullable=False)
    candidate_evidence_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("candidate_evidences.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="Needs Validation", nullable=False)
    interview_validation_status: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    confidence: Mapped[float] = mapped_column(Float, default=0.9, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    missing_aspects_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    validation_question: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    evidence_ids_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, onupdate=_utcnow, nullable=False)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="requirement_links")
    job_requirement: Mapped["JobRequirement"] = relationship("JobRequirement", back_populates="evidence_links")
    candidate_evidence: Mapped[Optional["CandidateEvidence"]] = relationship("CandidateEvidence", back_populates="requirement_links")
    evidence_associations: Mapped[List["RequirementEvidenceAssociation"]] = relationship(
        "RequirementEvidenceAssociation",
        back_populates="requirement_link",
        cascade="all, delete-orphan",
    )


class RequirementEvidenceAssociation(Base):
    """
    Explicit relational many-to-many association between a RequirementEvidenceLink
    and every supporting CandidateEvidence item (resume or interview phase).
    """
    __tablename__ = "requirement_evidence_associations"
    __table_args__ = (
        UniqueConstraint("requirement_link_id", "candidate_evidence_id", name="uq_req_link_evidence"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    requirement_link_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("requirement_evidence_links.id", ondelete="CASCADE"), index=True, nullable=False
    )
    candidate_evidence_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("candidate_evidences.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_phase: Mapped[str] = mapped_column(String(30), default="resume", nullable=False)  # resume | interview
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)

    requirement_link: Mapped["RequirementEvidenceLink"] = relationship(
        "RequirementEvidenceLink", back_populates="evidence_associations"
    )
    candidate_evidence: Mapped["CandidateEvidence"] = relationship(
        "CandidateEvidence", back_populates="associations"
    )
