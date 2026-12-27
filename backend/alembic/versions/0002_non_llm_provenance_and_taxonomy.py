"""Add document extraction/OCR metadata and evidence span provenance columns.

Revision ID: 0002_non_llm_provenance
Revises: 0001_initial_schema
Create Date: 2026-12-27
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_non_llm_provenance"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Additive metadata columns on candidate_documents (nullable or safely defaulted)
    with op.batch_alter_table("candidate_documents") as batch_op:
        batch_op.add_column(sa.Column("extraction_method", sa.String(length=50), nullable=True))
        batch_op.add_column(sa.Column("page_count", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("ocr_confidence", sa.Float(), nullable=True))
        batch_op.add_column(
            sa.Column("needs_manual_review", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("extractor_version", sa.String(length=64), nullable=True))

    # Additive span/provenance columns on candidate_evidences (nullable for legacy rows)
    with op.batch_alter_table("candidate_evidences") as batch_op:
        batch_op.add_column(sa.Column("page_number", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("char_start", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("char_end", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("section_name", sa.String(length=100), nullable=True))
        batch_op.add_column(sa.Column("extractor_name", sa.String(length=64), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("candidate_evidences") as batch_op:
        batch_op.drop_column("extractor_name")
        batch_op.drop_column("section_name")
        batch_op.drop_column("char_end")
        batch_op.drop_column("char_start")
        batch_op.drop_column("page_number")

    with op.batch_alter_table("candidate_documents") as batch_op:
        batch_op.drop_column("extractor_version")
        batch_op.drop_column("needs_manual_review")
        batch_op.drop_column("ocr_confidence")
        batch_op.drop_column("page_count")
        batch_op.drop_column("extraction_method")
