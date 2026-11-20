"""Add timestamped analysis results and consolidate analysis parameters."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "003_add_analysis_results"
down_revision: str | None = "002_add_analysis_date_range"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("analyses")}
    if "parameters" not in columns:
        op.add_column(
            "analyses",
            sa.Column("parameters", postgresql.JSONB(), nullable=True),
        )
        if "options" in columns:
            op.execute(
                """
                UPDATE analyses
                SET parameters = options || jsonb_build_object(
                    'start_datetime', COALESCE(
                        options->>'start_datetime',
                        data_start::text
                    )
                )
                WHERE parameters IS NULL
                """
            )
        op.execute("UPDATE analyses SET parameters = '{}'::jsonb WHERE parameters IS NULL")
        op.alter_column("analyses", "parameters", nullable=False)

    tables = inspect(bind).get_table_names()
    if "analysis_results" not in tables:
        op.create_table(
            "analysis_results",
            sa.Column("analysis_id", sa.String(length=36), nullable=False),
            sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
            sa.Column("window_seconds", sa.Integer(), nullable=False),
            sa.Column("value", sa.Float(), nullable=False),
            sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("analysis_id", "timestamp", "window_seconds"),
        )
        op.create_index(
            "ix_analysis_results_analysis_timestamp",
            "analysis_results",
            ["analysis_id", "timestamp"],
        )
        op.create_index(
            "ix_analysis_results_analysis_window_timestamp",
            "analysis_results",
            ["analysis_id", "window_seconds", "timestamp"],
        )

    if "result" in columns:
        op.execute(
            """
            INSERT INTO analysis_results (analysis_id, timestamp, window_seconds, value)
            SELECT analyses.id,
                   (point->>'timestamp')::timestamptz,
                   (series->>'window')::integer,
                   (point->>'value')::double precision
            FROM analyses
            CROSS JOIN LATERAL jsonb_array_elements(
                CASE WHEN jsonb_typeof(analyses.result->'windows') = 'array'
                     THEN analyses.result->'windows' ELSE '[]'::jsonb END
            ) AS series
            CROSS JOIN LATERAL jsonb_array_elements(
                CASE WHEN jsonb_typeof(series->'points') = 'array'
                     THEN series->'points' ELSE '[]'::jsonb END
            ) AS point
            WHERE analyses.result IS NOT NULL
            ON CONFLICT (analysis_id, timestamp, window_seconds) DO NOTHING
            """
        )


def downgrade() -> None:
    op.drop_index("ix_analysis_results_analysis_window_timestamp", table_name="analysis_results")
    op.drop_index("ix_analysis_results_analysis_timestamp", table_name="analysis_results")
    op.drop_table("analysis_results")
    op.drop_column("analyses", "parameters")
