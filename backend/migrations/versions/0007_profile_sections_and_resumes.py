"""Expand candidate profile sections and add private resume metadata.

Revision ID: 0007_profile_sections
Revises: 0006_candidate_profiles
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_profile_sections"
down_revision: Union[str, None] = "0006_candidate_profiles"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "candidate_profiles",
        sa.Column("it_skills", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("projects_summary", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("achievements_summary", sa.Text(), nullable=False, server_default=""),
    )
    op.add_column(
        "candidate_profiles",
        sa.Column("career_preferences", sa.Text(), nullable=False, server_default=""),
    )
    op.create_table(
        "candidate_resumes",
        sa.Column(
            "candidate_id",
            sa.Uuid(),
            sa.ForeignKey("candidate_profiles.candidate_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("storage_key", sa.String(length=80), nullable=False, unique=True),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("candidate_resumes")
    op.drop_column("candidate_profiles", "career_preferences")
    op.drop_column("candidate_profiles", "achievements_summary")
    op.drop_column("candidate_profiles", "projects_summary")
    op.drop_column("candidate_profiles", "it_skills")
