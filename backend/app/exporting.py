from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell

from .models import Analysis
from .services import iter_moment_samples

MOMENT_COLUMNS = ("Fecha", "ni", "sum vi", "sum vi^2", "sum vi^3", "sum vi^4")
SAMPLE_COLUMNS = ("Fecha y hora", "Ux", "Uy", "Uz", "V", "V²", "V³", "V⁴")


def _analysis_start(analysis: Analysis) -> datetime:
    raw_start = (analysis.parameters or {}).get("start_datetime")
    if raw_start:
        normalized = str(raw_start).replace("Z", "+00:00")
        return datetime.fromisoformat(normalized)
    return analysis.created_at


def build_moment_export_rows(
    analyses: list[Analysis],
    include_timestamps: bool,
) -> list[dict[str, Any]]:
    ordered = sorted(analyses, key=_analysis_start)
    rows = []
    for analysis in ordered:
        start = _analysis_start(analysis)
        metadata = (analysis.parameters or {}).get("result_metadata", {})
        row = {
            "Fecha": start.date().isoformat(),
            "ni": metadata.get("sample_count", 0),
            "sum vi": metadata.get("sum_v"),
            "sum vi^2": metadata.get("sum_v2"),
            "sum vi^3": metadata.get("sum_v3"),
            "sum vi^4": metadata.get("sum_v4"),
        }
        if include_timestamps:
            row = {
                "Fecha": row["Fecha"],
                "fecha_hora_inicio": start.replace(tzinfo=None),
                **{key: value for key, value in row.items() if key != "Fecha"},
            }
        rows.append(row)
    return rows


def _average_row(rows: list[dict[str, Any]], columns: list[str]) -> list[Any]:
    result: list[Any] = []
    for column in columns:
        if column == "Fecha":
            result.append("Promedio de días")
        elif column == "fecha_hora_inicio":
            result.append(None)
        else:
            values = [row[column] for row in rows if isinstance(row.get(column), (int, float))]
            result.append(sum(values) / len(values) if values else None)
    return result


def write_moments_workbook(
    output_path: str | Path,
    analyses: list[Analysis],
    rows: list[dict[str, Any]],
    include_headers: bool,
    include_average_and_daily_sheets: bool,
) -> None:
    workbook = Workbook(write_only=True)
    columns = list(rows[0]) if rows else list(MOMENT_COLUMNS)
    if include_average_and_daily_sheets:
        average_sheet = workbook.create_sheet("promedio")
        if include_headers:
            average_sheet.append(columns)
        average_sheet.append(_average_row(rows, columns))

        used_names: set[str] = {"promedio"}
        ordered_analyses = sorted(analyses, key=_analysis_start)
        for analysis, row in zip(ordered_analyses, rows):
            base_name = str(row["Fecha"])[:31]
            sheet_name = base_name
            duplicate = 2
            while sheet_name in used_names:
                suffix = f"_{duplicate}"
                sheet_name = f"{base_name[:31 - len(suffix)]}{suffix}"
                duplicate += 1
            used_names.add(sheet_name)
            sheet = workbook.create_sheet(sheet_name)
            if include_headers:
                sheet.append(SAMPLE_COLUMNS)
            source_path = Path(analysis.file_path)
            if not source_path.is_file():
                raise ValueError(
                    f"No se encuentra el archivo fuente del {row['Fecha']}; "
                    "vuelve a importar ese día para exportar sus muestras."
                )
            parameters = analysis.parameters or {}
            source_kind = parameters.get("moments_source", "components")
            components = parameters.get("components", ["u", "v"])
            start = _analysis_start(analysis)
            for sample in iter_moment_samples(
                source_path,
                source_kind,
                components,
            ):
                timestamp = WriteOnlyCell(
                    sheet,
                    value=start + timedelta(milliseconds=sample.sample_index * 100),
                )
                timestamp.number_format = "yyyy-mm-dd hh:mm:ss.0"
                sheet.append([
                    timestamp,
                    sample.components["u"],
                    sample.components["v"],
                    sample.components["w"],
                    sample.speed,
                    *sample.powers,
                ])
    else:
        sheet = workbook.create_sheet("momentos")
        if include_headers:
            sheet.append(columns)
        for row in rows:
            sheet.append([row.get(column) for column in columns])
    workbook.save(output_path)
