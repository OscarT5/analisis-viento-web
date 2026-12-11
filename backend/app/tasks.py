import csv
import logging
import os
import re
from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from .celery_app import celery_app
from .database import SessionLocal
from .exporting import build_moment_export_rows, write_moments_workbook
from .models import Analysis, AnalysisGraphics, AnalysisHistogramRow, AnalysisRecurrenceRow, AnalysisSpectrumRow, ExportJob
from .schemas import AnalysisOptions
from .services import calculate_moments, read_values, spectrum_analysis, validate_excel
from .streaming import stream_result_batches
from .recurrence import stream_recurrence_batches

logger = logging.getLogger(__name__)


def _iter_analysis_export_tables(database, analysis, include_timestamps: bool):
    mode = (analysis.parameters or {}).get("mode")
    if mode == "spectrum":
        rows = database.query(AnalysisSpectrumRow).filter(
            AnalysisSpectrumRow.analysis_id == analysis.id
        ).order_by(AnalysisSpectrumRow.series_type, AnalysisSpectrumRow.point_index).yield_per(5000)
        yield "espectro_fourier", ["serie", "periodo_segundos", "potencia"], (
            (row.series_type, row.x, row.y) for row in rows
        )
    elif mode == "histogram":
        rows = database.query(AnalysisHistogramRow).filter(
            AnalysisHistogramRow.analysis_id == analysis.id
        ).order_by(AnalysisHistogramRow.window_seconds, AnalysisHistogramRow.bin_start).yield_per(5000)
        yield "histograma", [
            "ventana_segundos", "rango_inicio", "rango_fin", "cantidad", "frecuencia_relativa",
        ], (
            (row.window_seconds, row.bin_start, row.bin_end, row.count, row.relative_frequency)
            for row in rows
        )
    elif mode == "recurrence":
        rows = database.query(AnalysisRecurrenceRow).filter(
            AnalysisRecurrenceRow.analysis_id == analysis.id
        ).order_by(AnalysisRecurrenceRow.timestamp, AnalysisRecurrenceRow.repetition).yield_per(5000)
        headers = ["repeticion", "dato_original", "dato_desfasado"]
        if include_timestamps:
            headers.insert(0, "timestamp")
        yield "recurrencia", headers, (
            ((row.timestamp.replace(tzinfo=None),) if include_timestamps else ())
            + (row.repetition, row.original_value, row.displaced_value)
            for row in rows
        )
    else:
        windows = database.query(AnalysisGraphics.window_seconds).filter(
            AnalysisGraphics.analysis_id == analysis.id
        ).distinct().order_by(AnalysisGraphics.window_seconds).all()
        headers = ["indice_turbulencia"]
        if include_timestamps:
            headers.insert(0, "timestamp")
        for (window,) in windows:
            rows = database.query(AnalysisGraphics).filter(
                AnalysisGraphics.analysis_id == analysis.id,
                AnalysisGraphics.window_seconds == window,
            ).order_by(AnalysisGraphics.timestamp).yield_per(5000)
            yield f"{window}s", headers, (
                ((row.timestamp.replace(tzinfo=None),) if include_timestamps else ())
                + (row.value,)
                for row in rows
            )


def _unique_sheet_name(existing_names: set[str], value: str) -> str:
    base = re.sub(r"[\[\]:*?/\\]", "_", value).strip("'")[:31] or "resultados"
    name = base
    suffix_index = 2
    while name in existing_names:
        suffix = f"_{suffix_index}"
        name = f"{base[:31 - len(suffix)]}{suffix}"
        suffix_index += 1
    existing_names.add(name)
    return name


@celery_app.task(bind=True, name="analysis.export")
def export_analysis_task(
    task,
    export_id: str,
    analysis_ids: list[str],
    mode: str,
    file_format: str,
    include_timestamps: bool,
    include_headers: bool,
    include_average_and_daily_sheets: bool,
):
    database = SessionLocal()
    export_job = None
    output_path: Path | None = None
    try:
        export_job = database.execute(
            select(ExportJob)
            .where(ExportJob.id == export_id, ExportJob.status == "pending")
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if export_job is None:
            return {"status": "skipped", "export_id": export_id}

        export_job.status = "running"
        database.commit()

        analyses = database.query(Analysis).filter(Analysis.id.in_(analysis_ids)).all()
        if len(analyses) != len(set(analysis_ids)):
            raise ValueError("Uno o más análisis ya no existen")
        if any((analysis.parameters or {}).get("mode") != mode for analysis in analyses):
            raise ValueError("Los análisis seleccionados deben ser del mismo tipo")
        if any(analysis.status != "completed" for analysis in analyses):
            raise ValueError("Espera a que todos los cálculos terminen")

        analyses.sort(key=lambda analysis: str((analysis.parameters or {}).get("start_datetime", "")))
        export_directory = Path(os.getenv("MEDIA_DIR", "/app/media")) / "exports"
        export_directory.mkdir(parents=True, exist_ok=True)
        output_path = export_directory / f"{export_id}.{file_format}"
        if file_format == "xlsx" and mode == "moments":
            rows = build_moment_export_rows(analyses, include_timestamps)
            write_moments_workbook(
                output_path,
                analyses,
                rows,
                include_headers,
                include_average_and_daily_sheets,
            )
        elif file_format == "xlsx":
            from openpyxl import Workbook

            workbook = Workbook(write_only=True)
            used_names = set()
            written_rows = 0
            multiple_analyses = len(analyses) > 1
            for analysis_index, analysis in enumerate(analyses, start=1):
                label = Path(analysis.original_filename).stem
                for table_name, headers, rows in _iter_analysis_export_tables(
                    database,
                    analysis,
                    include_timestamps,
                ):
                    raw_name = f"{analysis_index}_{label}_{table_name}" if multiple_analyses else table_name
                    sheet = workbook.create_sheet(_unique_sheet_name(used_names, raw_name))
                    if include_headers:
                        sheet.append(headers)
                    for row in rows:
                        sheet.append(row)
                        written_rows += 1
            if not written_rows:
                raise ValueError("No hay resultados para exportar")
            workbook.save(output_path)
        elif mode == "moments":
            rows = build_moment_export_rows(analyses, include_timestamps)
            with output_path.open("w", encoding="utf-8-sig", newline="") as output:
                writer = csv.writer(output)
                columns = list(rows[0])
                if include_headers:
                    writer.writerow(columns)
                writer.writerows([row[column] for column in columns] for row in rows)
        else:
            multiple_analyses = len(analyses) > 1
            written_rows = 0
            with output_path.open("w", encoding="utf-8-sig", newline="") as output:
                writer = csv.writer(output)
                headers_written = False
                for analysis in analyses:
                    for table_name, headers, rows in _iter_analysis_export_tables(
                        database,
                        analysis,
                        include_timestamps,
                    ):
                        if not headers_written:
                            prefix = ["analisis"] if multiple_analyses else []
                            writer.writerow([*prefix, "ventana_o_tipo", *headers]) if include_headers else None
                            headers_written = True
                        for row in rows:
                            prefix = [analysis.original_filename] if multiple_analyses else []
                            writer.writerow([*prefix, table_name, *row])
                            written_rows += 1
            if not written_rows:
                raise ValueError("No hay resultados para exportar")

        export_job.file_path = str(output_path)
        export_job.status = "completed"
        database.commit()
        task.update_state(state="SUCCESS", meta={"filename": export_job.filename})
        return {"status": "completed", "export_id": export_id}
    except Exception as error:
        database.rollback()
        if output_path is not None:
            output_path.unlink(missing_ok=True)
        export_job = database.get(ExportJob, export_id)
        if export_job is not None:
            export_job.status = "failed"
            export_job.error_message = str(error)
            database.commit()
        logger.exception("Analysis export %s failed", export_id)
        raise
    finally:
        database.close()


@celery_app.task(bind=True, name="analysis.run")
def run_analysis_task(task, analysis_id: str, file_path: str, options: dict):
    database = SessionLocal()
    preserve_source = False
    with database.begin():
        analysis = database.execute(
            select(Analysis)
            .where(
                Analysis.id == analysis_id,
                Analysis.status == "pending",
            )
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()

        if analysis is not None:
            analysis.status = "running"
            analysis.progress = 0

    if analysis is None:
        database.close()
        return {"status": "skipped", "analysis_id": analysis_id}

    try:
        def update_progress(value: int) -> None:
            analysis.progress = value
            database.commit()
            task.update_state(state="PROGRESS", meta={"progress": value})

        parsed_options = AnalysisOptions.model_validate(options)

        if parsed_options.mode == "moments":
            summary = calculate_moments(
                file_path,
                update_progress,
                parsed_options.moments_source,
                parsed_options.components,
            )
            sample_count = int(summary["sample_count"] or 0)
            parameters = dict(analysis.parameters)
            parameters["result_metadata"] = {
                **summary,
                "data_end": (
                    parsed_options.start_datetime + timedelta(
                        seconds=max(0, sample_count - 1) / 10
                    )
                ).isoformat() if sample_count else None,
            }
            analysis.parameters = parameters
            analysis.status = "completed"
            analysis.progress = 100
            database.commit()
            preserve_source = True
            return {"status": "completed", **summary}

        report = validate_excel(file_path)
        if not report.valid:
            raise ValueError(f"Excel inválido: {report.model_dump()}")

        if parsed_options.mode == "spectrum":
            spectrum = spectrum_analysis(read_values(file_path, parsed_options.components))
            database.query(AnalysisSpectrumRow).filter(
                AnalysisSpectrumRow.analysis_id == analysis_id
            ).delete(synchronize_session=False)
            for series_type, series_group in (
                ("spectrum", spectrum.spectrum),
                ("decomposition", spectrum.decomposition),
            ):
                for series in series_group:
                    for point_index, (x, y) in enumerate(zip(series.x, series.y)):
                        database.add(AnalysisSpectrumRow(
                            analysis_id=analysis_id,
                            series_type=f"{series_type}:{series.name}",
                            point_index=point_index,
                            x=x,
                            y=y,
                        ))
            analysis.status = "completed"
            analysis.progress = 100
            parameters = dict(analysis.parameters)
            sample_count = report.total_rows
            parameters["result_metadata"] = {
                "sample_count": sample_count,
                "data_end": (
                    parsed_options.start_datetime + timedelta(
                        seconds=max(0, sample_count - 1) / 10
                    )
                ).isoformat(),
            }
            analysis.parameters = parameters
            database.commit()
            return {"status": "completed", "sample_count": sample_count}

        if parsed_options.mode == "recurrence":
            database.query(AnalysisRecurrenceRow).filter(
                AnalysisRecurrenceRow.analysis_id == analysis_id
            ).delete(synchronize_session=False)
            database.commit()
            sample_count = 0
            for batch, sample_count in stream_recurrence_batches(
                file_path,
                parsed_options,
                update_progress,
                total_samples=report.total_rows,
            ):
                database.add_all(
                    AnalysisRecurrenceRow(
                        analysis_id=analysis_id,
                        timestamp=timestamp,
                        repetition=repetition,
                        original_value=original_value,
                        displaced_value=displaced_value,
                    )
                    for timestamp, repetition, original_value, displaced_value in batch
                )
                database.commit()

            analysis.status = "completed"
            analysis.progress = 100
            parameters = dict(analysis.parameters)
            parameters["result_metadata"] = {
                "sample_count": sample_count,
                "data_end": (
                    parsed_options.start_datetime + timedelta(
                        seconds=max(0, sample_count - 1) * parsed_options.average_seconds
                    )
                ).isoformat(),
            }
            analysis.parameters = parameters
            database.commit()
            return {"status": "completed", "sample_count": sample_count}

        database.query(AnalysisGraphics).filter(
            AnalysisGraphics.analysis_id == analysis_id
        ).delete(synchronize_session=False)
        database.commit()

        sample_count = 0
        for batch, sample_count in stream_result_batches(
            file_path,
            parsed_options,
            update_progress,
            total_samples=report.total_rows,
        ):
            database.add_all(
                AnalysisGraphics(
                    analysis_id=analysis_id,
                    timestamp=point.timestamp,
                    window_seconds=window,
                    value=point.value,
                )
                for window, point in batch
            )
            database.commit()

        if parsed_options.mode == "histogram":
            database.query(AnalysisHistogramRow).filter(
                AnalysisHistogramRow.analysis_id == analysis_id
            ).delete(synchronize_session=False)
            for window in parsed_options.windows:
                total, minimum, maximum = database.query(
                    func.count(AnalysisGraphics.value),
                    func.min(AnalysisGraphics.value),
                    func.max(AnalysisGraphics.value),
                ).filter(
                    AnalysisGraphics.analysis_id == analysis_id,
                    AnalysisGraphics.window_seconds == window,
                ).one()
                if not total:
                    continue
                bin_count = max(5, min(20, int(total ** 0.5)))
                if minimum == maximum:
                    edges = [minimum - 0.5, maximum + 0.5]
                else:
                    step = (maximum - minimum) / bin_count
                    edges = [minimum + step * index for index in range(bin_count + 1)]
                for index in range(len(edges) - 1):
                    lower, upper = edges[index], edges[index + 1]
                    condition = AnalysisGraphics.value >= lower
                    condition &= AnalysisGraphics.value <= upper if index == len(edges) - 2 else AnalysisGraphics.value < upper
                    count = database.query(func.count(AnalysisGraphics.value)).filter(
                        AnalysisGraphics.analysis_id == analysis_id,
                        AnalysisGraphics.window_seconds == window,
                        condition,
                    ).scalar() or 0
                    database.add(AnalysisHistogramRow(
                        analysis_id=analysis_id,
                        window_seconds=window,
                        bin_start=lower,
                        bin_end=upper,
                        count=count,
                        relative_frequency=count / total,
                    ))
            database.commit()

        analysis.status = "completed"
        analysis.progress = 100
        parameters = dict(analysis.parameters)
        parameters["result_metadata"] = {
            "sample_count": sample_count,
            "data_end": (
                parsed_options.start_datetime + timedelta(
                    seconds=max(0, sample_count - 1) / 10
                )
            ).isoformat(),
        }
        analysis.parameters = parameters
        database.commit()
        return {"status": "completed", "sample_count": sample_count}
    except Exception as error:
        analysis.status = "failed"
        analysis.error_message = str(error)
        database.commit()
        raise
    finally:
        database.close()
        if not preserve_source:
            Path(file_path).unlink(missing_ok=True)
