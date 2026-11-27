"""add_document_processing_fields

Revision ID: 86e30aa2fbfa
Revises: 44a69bb2c5d7
Create Date: 2026-11-28 00:26:15.113289

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "86e30aa2fbfa"
down_revision: str | Sequence[str] | None = "44a69bb2c5d7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Add processing timestamps/attempts and status index on documents.

    Existing rows keep status ``pending`` (server default already applied at
    insert time) with ``processing_attempts = 0``.
    """
    op.add_column(
        "documents",
        sa.Column("processing_started_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "documents",
        sa.Column(
            "processing_completed_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.add_column(
        "documents",
        sa.Column(
            "processing_attempts",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.create_index(
        op.f("ix_documents_status"),
        "documents",
        ["status"],
        unique=False,
    )


def downgrade() -> None:
    """Remove processing fields and status index."""
    op.drop_index(op.f("ix_documents_status"), table_name="documents")
    op.drop_column("documents", "processing_attempts")
    op.drop_column("documents", "processing_completed_at")
    op.drop_column("documents", "processing_started_at")
