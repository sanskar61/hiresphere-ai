"""Add structured job skills, experience, and source URL.

Revision ID: 0004_job_details
Revises: 0003_platform_admin
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0004_job_details"
down_revision: Union[str, None] = "0003_platform_admin"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        skills_type = postgresql.JSON(astext_type=sa.Text())
        skills_default = sa.text("'[]'::json")
    else:
        skills_type = sa.JSON()
        skills_default = sa.text("'[]'")
    op.add_column(
        "jobs",
        sa.Column(
            "required_skills",
            skills_type,
            server_default=skills_default,
            nullable=False,
        ),
    )
    op.add_column("jobs", sa.Column("experience_requirements", sa.String(length=180), nullable=True))
    op.add_column("jobs", sa.Column("original_url", sa.String(length=2048), nullable=True))


def downgrade() -> None:
    op.drop_column("jobs", "original_url")
    op.drop_column("jobs", "experience_requirements")
    op.drop_column("jobs", "required_skills")
