"""Rename analysis_results to analysis_graphics."""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

revision: str = "008_rename_graphics"
down_revision: str | None = "007_add_histograms"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = inspect(bind).get_table_names()
    if "analysis_results" in tables and "analysis_graphics" not in tables:
        op.rename_table("analysis_results", "analysis_graphics")
        op.execute("ALTER INDEX IF EXISTS ix_analysis_results_analysis_timestamp RENAME TO ix_analysis_graphics_analysis_timestamp")
        op.execute("ALTER INDEX IF EXISTS ix_analysis_results_analysis_window_timestamp RENAME TO ix_analysis_graphics_analysis_window_timestamp")


def downgrade() -> None:
    bind = op.get_bind()
    tables = inspect(bind).get_table_names()
    if "analysis_graphics" in tables and "analysis_results" not in tables:
        op.rename_table("analysis_graphics", "analysis_results")
        op.execute("ALTER INDEX IF EXISTS ix_analysis_graphics_analysis_timestamp RENAME TO ix_analysis_results_analysis_timestamp")
        op.execute("ALTER INDEX IF EXISTS ix_analysis_graphics_analysis_window_timestamp RENAME TO ix_analysis_results_analysis_window_timestamp")
