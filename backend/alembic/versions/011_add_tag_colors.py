"""Add colors to reusable tags."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "011_add_tag_colors"
down_revision: str | None = "010_add_tags"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tags", sa.Column("color", sa.String(length=7), nullable=True))
    op.execute(sa.text(
        "UPDATE tags SET color = '#' || substring(md5(name) from 1 for 6) WHERE color IS NULL"
    ))
    op.alter_column("tags", "color", nullable=False)


def downgrade() -> None:
    op.drop_column("tags", "color")
