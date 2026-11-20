"""Create persisted histogram bins."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "007_add_histograms"
down_revision: str | None = "006_remove_result"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    if "analysis_histograms" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "analysis_histograms",
        sa.Column("analysis_id", sa.String(length=36), nullable=False),
        sa.Column("window_seconds", sa.Integer(), nullable=False),
        sa.Column("bin_start", sa.Float(), nullable=False),
        sa.Column("bin_end", sa.Float(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("relative_frequency", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_id", "window_seconds", "bin_start"),
    )
    op.create_index(
        "ix_analysis_histograms_analysis_window",
        "analysis_histograms",
        ["analysis_id", "window_seconds"],
    )


def downgrade() -> None:
    op.drop_index("ix_analysis_histograms_analysis_window", table_name="analysis_histograms")
    op.drop_table("analysis_histograms")
