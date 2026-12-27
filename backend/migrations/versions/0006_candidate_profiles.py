"""Add opt-in candidate profiles.

Revision ID: 0006_candidate_profiles
Revises: 0005_job_categories
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_candidate_profiles"
down_revision: Union[str, None] = "0005_job_categories"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "candidate_profiles",
        sa.Column(
            "candidate_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("headline", sa.String(length=180), nullable=False, server_default=""),
        sa.Column("location", sa.String(length=180), nullable=False, server_default=""),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("skills", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("experience_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("education_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("profile_visible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_candidate_profiles_visible_location",
        "candidate_profiles",
        ["profile_visible", "location"],
    )


def downgrade() -> None:
    op.drop_index("ix_candidate_profiles_visible_location", table_name="candidate_profiles")
    op.drop_table("candidate_profiles")
