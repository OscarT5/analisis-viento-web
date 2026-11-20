"""Remove the obsolete summary result column."""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

revision: str = "006_remove_result"
down_revision: str | None = "005_remove_legacy_cols"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("analyses")}
    if "result" in columns:
        op.drop_column("analyses", "result")


def downgrade() -> None:
    raise RuntimeError(
        "La columna result se eliminó porque los puntos viven en analysis_results; "
        "restaura un backup para revertirla."
    )
