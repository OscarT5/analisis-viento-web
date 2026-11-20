"""Add Fourier and Van der Hoven spectrum results."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "012_add_analysis_spectra"
down_revision: str | None = "011_add_tag_colors"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "analysis_spectra",
        sa.Column("analysis_id", sa.String(length=36), nullable=False),
        sa.Column("series_type", sa.String(length=100), nullable=False),
        sa.Column("point_index", sa.Integer(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_id", "series_type", "point_index"),
    )
    op.create_index(
        "ix_analysis_spectra_analysis_series",
        "analysis_spectra",
        ["analysis_id", "series_type"],
    )


def downgrade() -> None:
    op.drop_index("ix_analysis_spectra_analysis_series", table_name="analysis_spectra")
    op.drop_table("analysis_spectra")
