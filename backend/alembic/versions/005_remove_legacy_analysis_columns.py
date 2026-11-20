"""Remove columns replaced by Analysis.parameters and analysis_results."""

from collections.abc import Sequence

from alembic import op
from sqlalchemy import inspect

revision: str = "005_remove_legacy_cols"
down_revision: str | None = "004_normalize_parameter_dates"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

LEGACY_COLUMNS = (
    "mode",
    "components",
    "windows",
    "options",
    "data_start",
    "data_end",
    "sample_count",
)


def upgrade() -> None:
    bind = op.get_bind()
    columns = {column["name"] for column in inspect(bind).get_columns("analyses")}
    for column in LEGACY_COLUMNS:
        if column in columns:
            op.drop_column("analyses", column)


def downgrade() -> None:
    raise RuntimeError(
        "La eliminación de columnas heredadas no se puede revertir automáticamente; "
        "restaura un backup de PostgreSQL si necesitas volver atrás."
    )
