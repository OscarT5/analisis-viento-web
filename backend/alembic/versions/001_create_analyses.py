"""Create analyses table and migrate legacy text columns to JSONB."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect
from sqlalchemy.dialects import postgresql

revision: str = "001_create_analyses"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def _create_table() -> None:
    op.create_table(
        "analyses",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("file_path", sa.String(length=500), nullable=False),
        sa.Column("mode", sa.String(length=30), nullable=False, server_default="graphic"),
        sa.Column("components", postgresql.JSONB(), nullable=False),
        sa.Column("windows", postgresql.JSONB(), nullable=False),
        sa.Column("options", postgresql.JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("progress", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("result", postgresql.JSONB(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )


def _migrate_existing_table(columns: set[str]) -> None:
    if "components" in columns:
        op.execute("ALTER TABLE analyses ALTER COLUMN components TYPE jsonb USING components::jsonb")
    if "windows" in columns:
        op.execute("ALTER TABLE analyses ALTER COLUMN windows TYPE jsonb USING windows::jsonb")
    if "options" in columns:
        op.execute("ALTER TABLE analyses ALTER COLUMN options DROP DEFAULT")
        op.execute("ALTER TABLE analyses ALTER COLUMN options TYPE jsonb USING options::jsonb")
        op.execute("ALTER TABLE analyses ALTER COLUMN options SET DEFAULT '{}'::jsonb")
    if "result_json" in columns and "result" not in columns:
        op.execute("ALTER TABLE analyses RENAME COLUMN result_json TO result")
        op.execute("ALTER TABLE analyses ALTER COLUMN result TYPE jsonb USING result::jsonb")


def upgrade() -> None:
    bind = op.get_bind()
    tables = inspect(bind).get_table_names()
    if "analyses" not in tables:
        _create_table()
    else:
        _migrate_existing_table({column["name"] for column in inspect(bind).get_columns("analyses")})


def downgrade() -> None:
    op.drop_table("analyses")
