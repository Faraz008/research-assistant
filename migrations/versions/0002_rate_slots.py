"""rate slots

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-31 21:29:41.654173
"""

from collections.abc import Sequence

from alembic import op

# revision identifiers used by Alembic.
revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade():
    op.execute("CREATE TABLE rate_slots (provider text PRIMARY KEY, next_at timestamptz NOT NULL)")


def downgrade():
    op.execute("DROP TABLE rate_slots")
