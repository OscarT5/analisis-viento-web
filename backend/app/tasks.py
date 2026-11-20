from datetime import timedelta
from pathlib import Path

from sqlalchemy import func, select

from .celery_app import celery_app
from .database import SessionLocal
from .models import Analysis, AnalysisGraphics, AnalysisHistogramRow, AnalysisRecurrenceRow, AnalysisSpectrumRow
from .schemas import AnalysisOptions
from .services import read_values, spectrum_analysis, validate_excel
from .streaming import stream_result_batches
from .recurrence import stream_recurrence_batches


@celery_app.task(bind=True, name="analysis.run")
def run_analysis_task(task, analysis_id: str, file_path: str, options: dict):
    database = SessionLocal()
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

        report = validate_excel(file_path)
        if not report.valid:
            raise ValueError(f"Excel inválido: {report.model_dump()}")

        parsed_options = AnalysisOptions.model_validate(options)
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
        Path(file_path).unlink(missing_ok=True)
