"""Add private profile photos for candidates and platform owners.

Revision ID: 0009_profile_photos
Revises: 0008_application_resumes
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0009_profile_photos"
down_revision: Union[str, None] = "0008_application_resumes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("users", sa.Column("photo_storage_key", sa.String(length=80), nullable=True))
    op.add_column("users", sa.Column("photo_content_type", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "photo_content_type")
    op.drop_column("users", "photo_storage_key")
