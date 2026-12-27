import uuid
from datetime import datetime
from typing import Optional, Any
from sqlalchemy import String, Text, Integer, JSON, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.core.database import Base


class EvaluationArea(Base):
    __tablename__ = "evaluation_areas"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    area_name: Mapped[str] = mapped_column(String(100), nullable=False)
    summary_notes: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="Needs Validation", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="evaluation_areas")


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    candidate_id: Mapped[str] = mapped_column(String(36), ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[str] = mapped_column(String(36), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False)
    interview_id: Mapped[Optional[str]] = mapped_column(String(36), ForeignKey("interviews.id", ondelete="CASCADE"), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    executive_summary: Mapped[str] = mapped_column(Text, nullable=False)
    requirements_coverage_summary: Mapped[Any] = mapped_column(JSON, nullable=True)
    key_strengths: Mapped[Any] = mapped_column(JSON, nullable=True)
    key_gaps: Mapped[Any] = mapped_column(JSON, nullable=True)
    recommended_next_steps: Mapped[Any] = mapped_column(JSON, nullable=True)
    report_json: Mapped[Any] = mapped_column(JSON, nullable=True)
    recruiter_notes_json: Mapped[Any] = mapped_column(JSON, nullable=True)
    recruiter_decision: Mapped[Optional[str]] = mapped_column(String(50), default="NOT_DECIDED", nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    candidate: Mapped["Candidate"] = relationship("Candidate", back_populates="reports")
    interview: Mapped[Optional["Interview"]] = relationship("Interview")
