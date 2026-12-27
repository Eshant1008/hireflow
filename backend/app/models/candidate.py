import uuid
from datetime import datetime
from typing import List, Optional, Any
from sqlalchemy import String, Text, JSON, DateTime, ForeignKey, Integer, Float, Boolean, false
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class Candidate(Base):
    __tablename__ = "candidates"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False, default="Candidate")
    last_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    headline: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    professional_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="processed", nullable=False)

    # Structured profile sections (JSON)
    skills_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    experience_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    education_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    projects_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    certifications_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)
    achievements_json: Mapped[Optional[Any]] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    job: Mapped["Job"] = relationship("Job", back_populates="candidates")
    documents: Mapped[List["CandidateDocument"]] = relationship("CandidateDocument", back_populates="candidate", cascade="all, delete-orphan")
    evidence_items: Mapped[List["CandidateEvidence"]] = relationship("CandidateEvidence", back_populates="candidate", cascade="all, delete-orphan")
    requirement_links: Mapped[List["RequirementEvidenceLink"]] = relationship("RequirementEvidenceLink", back_populates="candidate", cascade="all, delete-orphan")
    interviews: Mapped[List["Interview"]] = relationship("Interview", back_populates="candidate", cascade="all, delete-orphan")
    evaluation_areas: Mapped[List["EvaluationArea"]] = relationship("EvaluationArea", back_populates="candidate", cascade="all, delete-orphan")
    reports: Mapped[List["Report"]] = relationship("Report", back_populates="candidate", cascade="all, delete-orphan")


class CandidateDocument(Base):
    __tablename__ = "candidate_documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    document_type: Mapped[str] = mapped_column(String(50), default="resume", nullable=False)
    raw_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    extraction_method: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    page_count: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    ocr_confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    needs_manual_review: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    extractor_version: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    parsed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="documents")
    evidence_items: Mapped[List["CandidateEvidence"]] = relationship("CandidateEvidence", back_populates="document")
