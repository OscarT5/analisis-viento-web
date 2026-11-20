"""Normalize persisted parameter timestamps to ISO-8601."""

from collections.abc import Sequence

from alembic import op

revision: str = "004_normalize_parameter_dates"
down_revision: str | None = "003_add_analysis_results"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE analyses
        SET parameters = jsonb_set(
            parameters,
            '{start_datetime}',
            to_jsonb(to_char(data_start AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"Z\"')),
            true
        )
        WHERE data_start IS NOT NULL
        """
    )


def downgrade() -> None:
    pass
