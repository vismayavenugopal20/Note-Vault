"""add deleted_at to notes

Revision ID: 633cac9b8006
Revises: 8392b9414767
Create Date: 2026-12-05 13:50:03.925804

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import mysql

# revision identifiers, used by Alembic.
revision: str = "633cac9b8006"
down_revision: Union[str, Sequence[str], None] = "8392b9414767"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # deleted_at column already exists
    # ix_notes_deleted_at already exists
    # ix_notes_user_id already exists

    op.alter_column(
        "notes",
        "title",
        existing_type=mysql.VARCHAR(length=255),
        type_=sa.String(length=200),
        existing_nullable=False,
    )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_index(op.f("ix_notes_user_id"), table_name="notes")
    op.drop_index(op.f("ix_notes_deleted_at"), table_name="notes")

    op.alter_column(
        "notes",
        "title",
        existing_type=sa.String(length=200),
        type_=mysql.VARCHAR(length=255),
        existing_nullable=False,
    )

    op.drop_column("notes", "deleted_at")