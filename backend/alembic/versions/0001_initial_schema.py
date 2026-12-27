"""Initial HireFlow production schema

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-27
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("password_hash", sa.String(length=512), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False, server_default="recruiter"),
        sa.Column("organization", sa.String(length=255), nullable=False, server_default="Default Organization"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "user_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_token_hash", "user_sessions", ["token_hash"], unique=True)

    op.create_table(
        "jobs",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("company", sa.String(length=255), nullable=True),
        sa.Column("department", sa.String(length=255), nullable=True),
        sa.Column("raw_description", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "job_requirements",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("requirement_text", sa.Text(), nullable=False),
        sa.Column("importance", sa.String(length=50), nullable=False, server_default="must_have"),
        sa.Column("requirement_type", sa.String(length=50), nullable=False, server_default="skill"),
        sa.Column("weight", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_job_requirements_job_id", "job_requirements", ["job_id"])

    op.create_table(
        "candidates",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("first_name", sa.String(length=100), nullable=False, server_default="Candidate"),
        sa.Column("last_name", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("headline", sa.String(length=255), nullable=True),
        sa.Column("professional_summary", sa.Text(), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=50), nullable=True),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="processed"),
        sa.Column("skills_json", sa.JSON(), nullable=True),
        sa.Column("experience_json", sa.JSON(), nullable=True),
        sa.Column("education_json", sa.JSON(), nullable=True),
        sa.Column("projects_json", sa.JSON(), nullable=True),
        sa.Column("certifications_json", sa.JSON(), nullable=True),
        sa.Column("achievements_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_candidates_job_id", "candidates", ["job_id"])

    op.create_table(
        "candidate_documents",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("candidate_id", sa.String(length=36), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=512), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=True),
        sa.Column("document_type", sa.String(length=50), nullable=False, server_default="resume"),
        sa.Column("raw_text", sa.Text(), nullable=True),
        sa.Column("parsed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_candidate_documents_candidate_id", "candidate_documents", ["candidate_id"])
    op.create_index("ix_candidate_documents_file_hash", "candidate_documents", ["file_hash"])

    op.create_table(
        "interviews",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("candidate_id", sa.String(length=36), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="planned"),
        sa.Column("planned_duration", sa.Integer(), nullable=False, server_default="45"),
        sa.Column("focus_summary", sa.Text(), nullable=True),
        sa.Column("generated_at", sa.DateTime(), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(), nullable=True),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_interviews_candidate_id", "interviews", ["candidate_id"])
    op.create_index("ix_interviews_job_id", "interviews", ["job_id"])

    op.create_table(
        "interview_questions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("interview_id", sa.String(length=36), sa.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_requirement_id", sa.String(length=36), sa.ForeignKey("job_requirements.id", ondelete="SET NULL"), nullable=True),
        sa.Column("parent_question_id", sa.String(length=36), sa.ForeignKey("interview_questions.id", ondelete="CASCADE"), nullable=True),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=True),
        sa.Column("rationale", sa.Text(), nullable=True),
        sa.Column("question_type", sa.String(length=50), nullable=True),
        sa.Column("priority", sa.String(length=20), nullable=True),
        sa.Column("coverage_state_at_generation", sa.String(length=50), nullable=True),
        sa.Column("expected_evidence", sa.Text(), nullable=True),
        sa.Column("evidence_ids_json", sa.Text(), nullable=True),
        sa.Column("generated_by_ai", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("recruiter_modified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="UNASKED"),
        sa.Column("follow_up_depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("recruiter_notes", sa.Text(), nullable=True),
        sa.Column("order_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_interview_questions_interview_id", "interview_questions", ["interview_id"])

    op.create_table(
        "interview_answers",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("interview_question_id", sa.String(length=36), sa.ForeignKey("interview_questions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("is_latest", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("raw_transcript", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=50), nullable=False, server_default="manual_notes"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("assessment_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_interview_answers_question_id", "interview_answers", ["interview_question_id"])

    op.create_table(
        "candidate_evidences",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("candidate_id", sa.String(length=36), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("document_id", sa.String(length=36), sa.ForeignKey("candidate_documents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("job_requirement_id", sa.String(length=36), sa.ForeignKey("job_requirements.id", ondelete="SET NULL"), nullable=True),
        sa.Column("interview_question_id", sa.String(length=36), sa.ForeignKey("interview_questions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("interview_answer_id", sa.String(length=36), sa.ForeignKey("interview_answers.id", ondelete="SET NULL"), nullable=True),
        sa.Column("evidence_type", sa.String(length=50), nullable=False, server_default="skill"),
        sa.Column("claim", sa.Text(), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("source_location", sa.String(length=255), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column("validation_status", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_candidate_evidences_candidate_id", "candidate_evidences", ["candidate_id"])
    op.create_index("ix_candidate_evidences_job_requirement_id", "candidate_evidences", ["job_requirement_id"])
    op.create_index("ix_candidate_evidences_interview_question_id", "candidate_evidences", ["interview_question_id"])
    op.create_index("ix_candidate_evidences_interview_answer_id", "candidate_evidences", ["interview_answer_id"])

    op.create_table(
        "requirement_evidence_links",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("candidate_id", sa.String(length=36), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_requirement_id", sa.String(length=36), sa.ForeignKey("job_requirements.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_evidence_id", sa.String(length=36), sa.ForeignKey("candidate_evidences.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="Needs Validation"),
        sa.Column("interview_validation_status", sa.String(length=50), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0.9"),
        sa.Column("reasoning", sa.Text(), nullable=False),
        sa.Column("missing_aspects_json", sa.JSON(), nullable=True),
        sa.Column("validation_question", sa.Text(), nullable=True),
        sa.Column("evidence_ids_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("candidate_id", "job_requirement_id", name="uq_candidate_requirement_link"),
    )
    op.create_index("ix_req_ev_links_candidate_id", "requirement_evidence_links", ["candidate_id"])
    op.create_index("ix_req_ev_links_req_id", "requirement_evidence_links", ["job_requirement_id"])

    op.create_table(
        "requirement_evidence_associations",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("requirement_link_id", sa.String(length=36), sa.ForeignKey("requirement_evidence_links.id", ondelete="CASCADE"), nullable=False),
        sa.Column("candidate_evidence_id", sa.String(length=36), sa.ForeignKey("candidate_evidences.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source_phase", sa.String(length=30), nullable=False, server_default="resume"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("requirement_link_id", "candidate_evidence_id", name="uq_req_link_evidence"),
    )
    op.create_index("ix_req_ev_assoc_link_id", "requirement_evidence_associations", ["requirement_link_id"])
    op.create_index("ix_req_ev_assoc_ev_id", "requirement_evidence_associations", ["candidate_evidence_id"])

    op.create_table(
        "evaluation_areas",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("candidate_id", sa.String(length=36), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("area_name", sa.String(length=100), nullable=False),
        sa.Column("summary_notes", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=50), nullable=False, server_default="Needs Validation"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )

    op.create_table(
        "reports",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("candidate_id", sa.String(length=36), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("interview_id", sa.String(length=36), sa.ForeignKey("interviews.id", ondelete="CASCADE"), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("executive_summary", sa.Text(), nullable=False),
        sa.Column("requirements_coverage_summary", sa.JSON(), nullable=True),
        sa.Column("key_strengths", sa.JSON(), nullable=True),
        sa.Column("key_gaps", sa.JSON(), nullable=True),
        sa.Column("recommended_next_steps", sa.JSON(), nullable=True),
        sa.Column("report_json", sa.JSON(), nullable=True),
        sa.Column("recruiter_notes_json", sa.JSON(), nullable=True),
        sa.Column("recruiter_decision", sa.String(length=50), nullable=True, server_default="NOT_DECIDED"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_reports_interview_id", "reports", ["interview_id"])

    op.create_table(
        "audit_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("candidate_id", sa.String(length=36), sa.ForeignKey("candidates.id", ondelete="SET NULL"), nullable=True),
        sa.Column("job_id", sa.String(length=36), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_type", sa.String(length=50), nullable=False, server_default="system"),
        sa.Column("actor_id", sa.String(length=100), nullable=True),
        sa.Column("action", sa.String(length=100), nullable=False),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
    )
    op.create_index("ix_audit_events_timestamp", "audit_events", ["timestamp"])


def downgrade() -> None:
    for table in [
        "audit_events",
        "reports",
        "evaluation_areas",
        "requirement_evidence_associations",
        "requirement_evidence_links",
        "candidate_evidences",
        "interview_answers",
        "interview_questions",
        "interviews",
        "candidate_documents",
        "candidates",
        "job_requirements",
        "jobs",
        "user_sessions",
        "users",
    ]:
        op.drop_table(table)
