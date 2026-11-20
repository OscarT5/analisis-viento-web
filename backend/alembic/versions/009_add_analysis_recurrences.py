"""Create timestamped recurrence pairs."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision: str = "009_add_recurrences"
down_revision: str | None = "008_rename_graphics"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    if "analysis_recurrences" in inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "analysis_recurrences",
        sa.Column("analysis_id", sa.String(length=36), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("repetition", sa.Integer(), nullable=False),
        sa.Column("original_value", sa.Float(), nullable=False),
        sa.Column("displaced_value", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_id", "timestamp", "repetition"),
    )
    op.create_index(
        "ix_analysis_recurrences_analysis_timestamp",
        "analysis_recurrences",
        ["analysis_id", "timestamp"],
    )


def downgrade() -> None:
    op.drop_index("ix_analysis_recurrences_analysis_timestamp", table_name="analysis_recurrences")
    op.drop_table("analysis_recurrences")
