"""mark chunks that hold nothing but the document title

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing rows get the right value when the next ingestion rebuilds them.
    op.execute("ALTER TABLE chunks ADD COLUMN title_only boolean NOT NULL DEFAULT false")
    op.execute(
        "COMMENT ON COLUMN chunks.title_only IS "
        "'no rules in it, only the document title; excluded from retrieval'"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE chunks DROP COLUMN title_only")
