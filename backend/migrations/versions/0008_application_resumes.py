"""Allow candidates to attach a resume to an application.

Revision ID: 0008_application_resumes
Revises: 0007_profile_sections
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_application_resumes"
down_revision: Union[str, None] = "0007_profile_sections"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("applications", sa.Column("resume_storage_key", sa.String(length=80), nullable=True))
    op.add_column("applications", sa.Column("resume_filename", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("applications", "resume_filename")
    op.drop_column("applications", "resume_storage_key")
