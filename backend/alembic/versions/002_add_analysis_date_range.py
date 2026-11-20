"""Persist analysis date range and sample count."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "002_add_analysis_date_range"
down_revision: str | None = "001_create_analyses"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("analyses")}
    if "data_start" not in columns:
        op.add_column("analyses", sa.Column("data_start", sa.DateTime(timezone=True), nullable=True))
    if "data_end" not in columns:
        op.add_column("analyses", sa.Column("data_end", sa.DateTime(timezone=True), nullable=True))
    if "sample_count" not in columns:
        op.add_column("analyses", sa.Column("sample_count", sa.Integer(), nullable=True))

    op.execute(
        """
        UPDATE analyses
        SET data_start = COALESCE(
            NULLIF(options->>'start_datetime', '')::timestamptz,
            created_at::timestamptz
        )
        WHERE data_start IS NULL
        """
    )
    op.alter_column("analyses", "data_start", nullable=False)


def downgrade() -> None:
    op.drop_column("analyses", "sample_count")
    op.drop_column("analyses", "data_end")
    op.drop_column("analyses", "data_start")
