"""Create reusable analysis tags."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "010_add_tags"
down_revision: str | None = "009_add_recurrences"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "analysis_tags",
        sa.Column("analysis_id", sa.String(length=36), nullable=False),
        sa.Column("tag_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["analysis_id"], ["analyses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["tag_id"], ["tags.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("analysis_id", "tag_id"),
    )
    op.create_index("ix_analysis_tags_tag_id", "analysis_tags", ["tag_id"])
    op.execute(sa.text("""
        INSERT INTO tags (name)
        SELECT DISTINCT trim(value)
        FROM analyses
        CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE
                WHEN jsonb_typeof(parameters->'tags') = 'array' THEN parameters->'tags'
                ELSE '[]'::jsonb
            END
        ) AS values(value)
        WHERE trim(value) <> ''
        ON CONFLICT (name) DO NOTHING
    """))
    op.execute(sa.text("""
        INSERT INTO analysis_tags (analysis_id, tag_id)
        SELECT analyses.id, tags.id
        FROM analyses
        CROSS JOIN LATERAL jsonb_array_elements_text(
            CASE
                WHEN jsonb_typeof(analyses.parameters->'tags') = 'array' THEN analyses.parameters->'tags'
                ELSE '[]'::jsonb
            END
        ) AS values(value)
        JOIN tags ON tags.name = trim(values.value)
        ON CONFLICT DO NOTHING
    """))


def downgrade() -> None:
    op.drop_index("ix_analysis_tags_tag_id", table_name="analysis_tags")
    op.drop_table("analysis_tags")
    op.drop_table("tags")
