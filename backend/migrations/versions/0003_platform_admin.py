"""Add a platform administrator role.

Revision ID: 0003_platform_admin
Revises: 0002_recruitment_mvp
Create Date: 2026-12-26
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_platform_admin"
down_revision: Union[str, None] = "0002_recruitment_mvp"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'platform_admin'")


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    has_admins = bind.scalar(sa.text("SELECT EXISTS (SELECT 1 FROM users WHERE role = 'platform_admin')"))
    if has_admins:
        raise RuntimeError("Cannot remove platform_admin role while platform administrator accounts exist.")
    op.execute("ALTER TYPE user_role RENAME TO user_role_old")
    op.execute("CREATE TYPE user_role AS ENUM ('candidate', 'recruiter')")
    op.execute("ALTER TABLE users ALTER COLUMN role TYPE user_role USING role::text::user_role")
    op.execute("DROP TYPE user_role_old")
