"""Add job category field.

Revision ID: 0005_job_categories
Revises: 0004_job_details
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_job_categories"
down_revision: Union[str, None] = "0004_job_details"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "jobs",
        sa.Column("job_category", sa.String(length=120), server_default="Other", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("jobs", "job_category")
