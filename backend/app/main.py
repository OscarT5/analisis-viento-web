import os
import secrets
import shutil
import tempfile
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import ValidationError
from starlette.background import BackgroundTask
from sqlalchemy import func
from sqlalchemy.orm import Session

from .database import get_db
from .models import Analysis, AnalysisGraphics, AnalysisHistogramRow, AnalysisRecurrenceRow, AnalysisSpectrumRow, ExportJob, Tag
from .schemas import (
    AnalysisCreateResponse,
    AnalysisOptions,
    AnalysisResponse,
    AnalysisListItem,
    AnalysisTaskResponse,
    AnalysisResult,
    HistogramResult,
    PlotSeries,
    WindowSeries,
    HealthResponse,
    WorkerItem,
    TagCreate,
    TagResponse,
    ExportJobResponse,
    AnalysisExportRequest,
)
from .tasks import export_analysis_task, run_analysis_task

MEDIA_DIR = Path(os.getenv("MEDIA_DIR", "/app/media"))
MEDIA_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="Turbulencia API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def parse_analysis_parameters(analysis: Analysis) -> AnalysisOptions:
    allowed = set(AnalysisOptions.model_fields)
    parameters = {
        key: value
        for key, value in (analysis.parameters or {}).items()
        if key in allowed
    }
    raw_start = parameters.get("start_datetime")
    if raw_start:
        normalized = str(raw_start).replace(" ", "T", 1)
        if normalized.endswith("+00"):
            normalized = f"{normalized}:00"
        parameters["start_datetime"] = normalized
    else:
        parameters["start_datetime"] = analysis.created_at.isoformat()
    return AnalysisOptions.model_validate(parameters)


def analysis_tags(analysis: Analysis) -> list[Tag]:
    if analysis.tags:
        return analysis.tags
    return []


def get_or_create_tags(names: list[str], database: Session) -> list[Tag]:
    result: list[Tag] = []
    for name in names:
        existing = database.query(Tag).filter(func.lower(Tag.name) == name.lower()).first()
        if existing is None:
            existing = Tag(name=name, color=f"#{secrets.token_hex(3)}")
            database.add(existing)
            database.flush()
        result.append(existing)
    return result


@app.get("/api/tags", response_model=list[TagResponse])
def list_tags(database: Session = Depends(get_db)) -> list[Tag]:
    return database.query(Tag).order_by(func.lower(Tag.name)).all()


@app.post("/api/tags", response_model=TagResponse, status_code=201)
def create_tag(payload: TagCreate, database: Session = Depends(get_db)) -> Tag:
    name = payload.name.strip()
    existing = database.query(Tag).filter(func.lower(Tag.name) == name.lower()).first()
    if existing is not None:
        return existing
    tag = Tag(name=name, color=payload.color or f"#{secrets.token_hex(3)}")
    database.add(tag)
    database.commit()
    database.refresh(tag)
    return tag


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok")


@app.post("/api/analyses", status_code=202, response_model=AnalysisCreateResponse)
def create_analysis(
    file: UploadFile = File(...),
    options: str = Form(...),
    database: Session = Depends(get_db),
):
    try:
        parsed_options = AnalysisOptions.model_validate_json(options)
    except ValidationError as error:
        raise HTTPException(status_code=422, detail=error.errors()) from error
    suffix = Path(file.filename or "data.xlsx").suffix.lower()
    if suffix not in {".xlsx", ".xlsm"} and not (
        parsed_options.mode == "moments" and suffix == ".csv"
    ):
        allowed = ".csv, .xlsx o .xlsm" if parsed_options.mode == "moments" else ".xlsx o .xlsm"
        raise HTTPException(status_code=400, detail=f"El archivo debe ser {allowed}")

    analysis_id = str(uuid.uuid4())
    file_path = MEDIA_DIR / f"{analysis_id}{suffix}"
    with file_path.open("wb") as destination:
        shutil.copyfileobj(file.file, destination)

    analysis = Analysis(
        id=analysis_id,
        original_filename=file.filename or "mediciones.xlsx",
        file_path=str(file_path),
        parameters=parsed_options.model_dump(mode="json"),
    )
    analysis.tags = get_or_create_tags(parsed_options.tags, database)
    database.add(analysis)
    database.commit()

    task = run_analysis_task.delay(analysis_id, str(file_path), parsed_options.model_dump())
    return AnalysisCreateResponse(id=analysis_id, task_id=task.id, status="pending")


@app.get("/api/analyses/{analysis_id}/export")
def export_analysis(
    analysis_id: str,
    format: str = "xlsx",
    include_timestamps: bool = True,
    include_headers: bool = True,
    database: Session = Depends(get_db),
):
    import pandas as pd

    analysis = database.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Análisis no encontrado")
    if format not in {"xlsx", "csv"}:
        raise HTTPException(status_code=422, detail="format debe ser xlsx o csv")

    parameters = parse_analysis_parameters(analysis)
    tables: dict[str, object] = {}
    if parameters.mode == "moments":
        metadata = (analysis.parameters or {}).get("result_metadata", {})
        tables["momentos"] = pd.DataFrame([{
            "Fecha": parameters.start_datetime.date().isoformat(),
            **({"fecha_hora_inicio": parameters.start_datetime.replace(tzinfo=None)} if include_timestamps else {}),
            "ni": metadata.get("sample_count", 0),
            "sum vi": metadata.get("sum_v"),
            "sum vi^2": metadata.get("sum_v2"),
            "sum vi^3": metadata.get("sum_v3"),
            "sum vi^4": metadata.get("sum_v4"),
        }])
    elif parameters.mode == "spectrum":
        rows = database.query(AnalysisSpectrumRow).filter(
            AnalysisSpectrumRow.analysis_id == analysis_id
        ).order_by(AnalysisSpectrumRow.series_type, AnalysisSpectrumRow.point_index).all()
        tables["espectro_fourier"] = pd.DataFrame([{
            "serie": row.series_type,
            "periodo_segundos": row.x,
            "potencia": row.y,
        } for row in rows])
    elif parameters.mode == "histogram":
        rows = database.query(AnalysisHistogramRow).filter(
            AnalysisHistogramRow.analysis_id == analysis_id
        ).order_by(AnalysisHistogramRow.window_seconds, AnalysisHistogramRow.bin_start).all()
        tables["histograma"] = pd.DataFrame([{
            "ventana_segundos": row.window_seconds,
            "rango_inicio": row.bin_start,
            "rango_fin": row.bin_end,
            "cantidad": row.count,
            "frecuencia_relativa": row.relative_frequency,
        } for row in rows])
    elif parameters.mode == "recurrence":
        rows = database.query(AnalysisRecurrenceRow).filter(
            AnalysisRecurrenceRow.analysis_id == analysis_id
        ).order_by(AnalysisRecurrenceRow.timestamp, AnalysisRecurrenceRow.repetition).all()
        tables["recurrencia"] = pd.DataFrame([{
            **({"timestamp": row.timestamp.replace(tzinfo=None)} if include_timestamps else {}),
            "repeticion": row.repetition,
            "dato_original": row.original_value,
            "dato_desfasado": row.displaced_value,
        } for row in rows])
    else:
        rows = database.query(AnalysisGraphics).filter(
            AnalysisGraphics.analysis_id == analysis_id
        ).order_by(AnalysisGraphics.window_seconds, AnalysisGraphics.timestamp).all()
        for window in sorted({row.window_seconds for row in rows}):
            tables[f"{window}s"] = pd.DataFrame([{
                **({"timestamp": row.timestamp.replace(tzinfo=None)} if include_timestamps else {}),
                "indice_turbulencia": row.value,
            } for row in rows if row.window_seconds == window])

    if not any(not dataframe.empty for dataframe in tables.values()):
        raise HTTPException(status_code=404, detail="No hay resultados para exportar")

    suffix = ".xlsx" if format == "xlsx" else ".csv"
    temporary = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    temporary.close()
    output_path = temporary.name
    if format == "xlsx":
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            for sheet_name, dataframe in tables.items():
                dataframe.to_excel(writer, sheet_name=sheet_name[:31], index=False, header=include_headers)
    else:
        dataframes = []
        for sheet_name, dataframe in tables.items():
            copy = dataframe.copy()
            if parameters.mode != "moments":
                copy.insert(0, "ventana_o_tipo", sheet_name)
            dataframes.append(copy)
        pd.concat(dataframes, ignore_index=True).to_csv(
            output_path, index=False, header=include_headers, encoding="utf-8-sig"
        )

    return FileResponse(
        output_path,
        filename=f"{Path(analysis.original_filename).stem}_resultados{suffix}",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv",
        background=BackgroundTask(lambda: Path(output_path).unlink(missing_ok=True)),
    )


@app.post("/api/analyses/export", response_model=ExportJobResponse, status_code=202)
def create_analysis_export(
    payload: AnalysisExportRequest,
    database: Session = Depends(get_db),
) -> ExportJobResponse:
    analysis_ids = list(dict.fromkeys(payload.analysis_ids))
    analyses = database.query(Analysis).filter(Analysis.id.in_(analysis_ids)).all()
    if len(analyses) != len(analysis_ids):
        raise HTTPException(status_code=404, detail="Uno o más análisis no existen")
    modes = {parse_analysis_parameters(analysis).mode for analysis in analyses}
    if len(modes) != 1:
        raise HTTPException(status_code=422, detail="Solo se pueden combinar análisis del mismo tipo")
    if any(analysis.status != "completed" for analysis in analyses):
        raise HTTPException(status_code=409, detail="Espera a que todos los cálculos terminen")

    dates = sorted(
        parse_analysis_parameters(analysis).start_datetime.date().isoformat()
        for analysis in analyses
    )
    first_date, last_date = dates[0], dates[-1]
    export_mode = next(iter(modes))
    export_id = str(uuid.uuid4())
    job = ExportJob(
        id=export_id,
        status="pending",
        filename=f"{'momentos' if export_mode == 'moments' else 'resultados'}_{first_date}_a_{last_date}.{payload.format}",
    )
    database.add(job)
    database.commit()

    try:
        export_analysis_task.delay(
            export_id,
            analysis_ids,
            export_mode,
            payload.format,
            payload.include_timestamps,
            payload.include_headers,
            payload.include_average_and_daily_sheets,
        )
    except Exception as error:
        job.status = "failed"
        job.error_message = str(error)
        database.commit()
        raise HTTPException(status_code=503, detail="No se pudo iniciar la exportación en segundo plano") from error

    return ExportJobResponse(
        id=job.id,
        status=job.status,
        filename=job.filename,
        created_at=job.created_at,
    )


@app.get("/api/analyses/export")
def export_selected_moments(
    analysis_ids: list[str] = Query(default=[]),
    format: str = "xlsx",
    include_timestamps: bool = True,
    include_headers: bool = True,
    database: Session = Depends(get_db),
):
    import pandas as pd

    if not analysis_ids or len(analysis_ids) > 100:
        raise HTTPException(status_code=422, detail="Selecciona entre 1 y 100 días para exportar")
    if format not in {"xlsx", "csv"}:
        raise HTTPException(status_code=422, detail="format debe ser xlsx o csv")

    analyses = [database.get(Analysis, analysis_id) for analysis_id in dict.fromkeys(analysis_ids)]
    if any(analysis is None for analysis in analyses):
        raise HTTPException(status_code=404, detail="Uno o más análisis no existen")
    selected = [analysis for analysis in analyses if analysis is not None]
    if any(parse_analysis_parameters(analysis).mode != "moments" for analysis in selected):
        raise HTTPException(status_code=422, detail="Solo se pueden combinar resultados de momentos")
    if any(analysis.status != "completed" for analysis in selected):
        raise HTTPException(status_code=409, detail="Espera a que todos los cálculos terminen")

    selected.sort(key=lambda analysis: parse_analysis_parameters(analysis).start_datetime)
    rows = []
    for analysis in selected:
        parameters = parse_analysis_parameters(analysis)
        metadata = (analysis.parameters or {}).get("result_metadata", {})
        rows.append({
            "Fecha": parameters.start_datetime.date().isoformat(),
            **({"fecha_hora_inicio": parameters.start_datetime.replace(tzinfo=None)} if include_timestamps else {}),
            "ni": metadata.get("sample_count", 0),
            "sum vi": metadata.get("sum_v"),
            "sum vi^2": metadata.get("sum_v2"),
            "sum vi^3": metadata.get("sum_v3"),
            "sum vi^4": metadata.get("sum_v4"),
        })

    suffix = ".xlsx" if format == "xlsx" else ".csv"
    temporary = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    temporary.close()
    output_path = temporary.name
    dataframe = pd.DataFrame(rows)
    if format == "xlsx":
        with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
            dataframe.to_excel(writer, sheet_name="momentos", index=False, header=include_headers)
    else:
        dataframe.to_csv(output_path, index=False, header=include_headers, encoding="utf-8-sig")

    first_date = parse_analysis_parameters(selected[0]).start_datetime
    return FileResponse(
        output_path,
        filename=f"momentos_{first_date.year}-{first_date.month:02d}{suffix}",
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if format == "xlsx" else "text/csv",
        background=BackgroundTask(lambda: Path(output_path).unlink(missing_ok=True)),
    )


@app.get("/api/exports", response_model=list[ExportJobResponse])
def list_export_jobs(database: Session = Depends(get_db)) -> list[ExportJobResponse]:
    jobs = database.query(ExportJob).order_by(ExportJob.created_at.desc()).limit(20).all()
    return [
        ExportJobResponse(
            id=job.id,
            status=job.status,
            filename=job.filename,
            created_at=job.created_at,
            error=job.error_message,
            download_url=f"/api/exports/{job.id}/download" if job.status == "completed" else None,
        )
        for job in jobs
    ]


@app.get("/api/exports/{export_id}/download")
def download_export(export_id: str, database: Session = Depends(get_db)):
    job = database.get(ExportJob, export_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Exportación no encontrada")
    if job.status != "completed" or not job.file_path:
        raise HTTPException(status_code=409, detail="La exportación todavía no está lista")

    output_path = Path(job.file_path).resolve()
    export_directory = (MEDIA_DIR / "exports").resolve()
    if export_directory not in output_path.parents or not output_path.is_file():
        raise HTTPException(status_code=404, detail="El archivo de exportación no está disponible")
    return FileResponse(
        output_path,
        filename=job.filename,
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            if output_path.suffix.lower() == ".xlsx"
            else "text/csv"
        ),
    )


@app.get("/api/analyses/{analysis_id}", response_model=AnalysisResponse)
def get_analysis(
    analysis_id: str,
    start_datetime: datetime | None = None,
    end_datetime: datetime | None = None,
    window_seconds: list[int] | None = None,
    database: Session = Depends(get_db),
) -> AnalysisResponse:
    analysis = database.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Análisis no encontrado")

    parameters = parse_analysis_parameters(analysis)
    metadata = (analysis.parameters or {}).get("result_metadata", {})
    if parameters.mode == "moments":
        sample_count = int(metadata.get("sample_count", 0))
        result = AnalysisResult.model_validate({
            "mode": parameters.mode,
            "components": parameters.components,
            "title": "Momentos de velocidad horizontal",
            "sample_count": sample_count,
            "data_start": parameters.start_datetime,
            "data_end": metadata.get("data_end") or parameters.start_datetime,
            "windows": [],
            "moments": {
                "days": [{
                    "date": parameters.start_datetime,
                    "sample_count": sample_count,
                    "sum_v": metadata.get("sum_v"),
                    "sum_v2": metadata.get("sum_v2"),
                    "sum_v3": metadata.get("sum_v3"),
                    "sum_v4": metadata.get("sum_v4"),
                }],
            },
        }) if "sample_count" in metadata else None
        return AnalysisResponse(
            id=analysis.id,
            filename=analysis.original_filename,
            mode=parameters.mode,
            components=parameters.components,
            data_start=parameters.start_datetime,
            data_end=metadata.get("data_end"),
            sample_count=metadata.get("sample_count"),
            parameters=parameters,
            status=analysis.status,
            progress=analysis.progress,
            error=analysis.error_message,
            result=result,
            tags=analysis_tags(analysis),
        )

    if parameters.mode == "spectrum":
        rows = database.query(AnalysisSpectrumRow).filter(
            AnalysisSpectrumRow.analysis_id == analysis.id
        ).order_by(AnalysisSpectrumRow.series_type, AnalysisSpectrumRow.point_index).all()
        grouped: dict[str, list[AnalysisSpectrumRow]] = {}
        for row in rows:
            grouped.setdefault(row.series_type, []).append(row)
        spectrum_series = [
            PlotSeries(
                name=series_type.split(":", 1)[1],
                x=[row.x for row in series_rows],
                y=[row.y for row in series_rows],
            )
            for series_type, series_rows in grouped.items()
        ]
        result = AnalysisResult.model_validate({
            "mode": parameters.mode,
            "components": parameters.components,
            "title": "Fourier / Van der Hoven",
            "sample_count": metadata.get("sample_count", 0),
            "data_start": parameters.start_datetime,
            "data_end": metadata.get("data_end", parameters.start_datetime),
            "windows": [],
            "histogram": None,
            "recurrence": None,
            "spectrum": {
                "spectrum": [series.model_dump(mode="json") for series in spectrum_series if series.name.startswith("PSD")],
                "decomposition": [series.model_dump(mode="json") for series in spectrum_series if not series.name.startswith("PSD")],
            },
        }) if rows else None
        return AnalysisResponse(
            id=analysis.id,
            filename=analysis.original_filename,
            mode=parameters.mode,
            components=parameters.components,
            data_start=parameters.start_datetime,
            data_end=metadata.get("data_end"),
            sample_count=metadata.get("sample_count"),
            parameters=parameters,
            status=analysis.status,
            progress=analysis.progress,
            error=analysis.error_message,
            result=result,
            tags=analysis_tags(analysis),
        )

    if parameters.mode == "recurrence":
        recurrence_rows = database.query(AnalysisRecurrenceRow).filter(
            AnalysisRecurrenceRow.analysis_id == analysis.id
        ).order_by(AnalysisRecurrenceRow.timestamp, AnalysisRecurrenceRow.repetition).all()
        recurrence_by_repetition: dict[int, list[AnalysisRecurrenceRow]] = {}
        for row in recurrence_rows:
            recurrence_by_repetition.setdefault(row.repetition, []).append(row)
        recurrence_series = [
            PlotSeries(
                name=f"Desfase {parameters.recurrence_lag * repetition}s",
                x=[row.original_value for row in rows],
                y=[row.displaced_value for row in rows],
            )
            for repetition, rows in sorted(recurrence_by_repetition.items())
        ]
        result = AnalysisResult.model_validate({
            "mode": parameters.mode,
            "components": parameters.components,
            "title": "Diagrama de recurrencias",
            "sample_count": metadata.get("sample_count", 0),
            "data_start": parameters.start_datetime,
            "data_end": metadata.get("data_end", parameters.start_datetime),
            "windows": [],
            "histogram": None,
            "recurrence": [series.model_dump(mode="json") for series in recurrence_series],
        }) if recurrence_series else None
        return AnalysisResponse(
            id=analysis.id,
            filename=analysis.original_filename,
            mode=parameters.mode,
            components=parameters.components,
            data_start=parameters.start_datetime,
            data_end=metadata.get("data_end"),
            sample_count=metadata.get("sample_count"),
            parameters=parameters,
            status=analysis.status,
            progress=analysis.progress,
            error=analysis.error_message,
            result=result,
            tags=analysis_tags(analysis),
        )

    histogram = None
    if parameters.mode == "histogram":
        histogram_rows = database.query(AnalysisHistogramRow).filter(
            AnalysisHistogramRow.analysis_id == analysis.id
        ).order_by(AnalysisHistogramRow.window_seconds, AnalysisHistogramRow.bin_start).all()
        histogram_series = []
        bins = []
        for window in sorted({row.window_seconds for row in histogram_rows}):
            window_rows = [row for row in histogram_rows if row.window_seconds == window]
            bins.extend([row.bin_start for row in window_rows] + ([window_rows[-1].bin_end] if window_rows else []))
            values = window_rows
            histogram_series.append(PlotSeries(
                name=f"{window}s",
                x=[row.bin_start for row in values],
                y=[row.relative_frequency if parameters.frequency == "relative" else row.count for row in values],
            ))
        if histogram_series:
            histogram = HistogramResult(bins=sorted(set(bins)), series=histogram_series)

    query = database.query(AnalysisGraphics).filter(AnalysisGraphics.analysis_id == analysis.id)
    if start_datetime:
        query = query.filter(AnalysisGraphics.timestamp >= start_datetime)
    if end_datetime:
        query = query.filter(AnalysisGraphics.timestamp <= end_datetime)
    if window_seconds:
        query = query.filter(AnalysisGraphics.window_seconds.in_(window_seconds))
    rows = query.order_by(AnalysisGraphics.window_seconds, AnalysisGraphics.timestamp).all()
    grouped: dict[int, list] = {}
    for row in rows:
        grouped.setdefault(row.window_seconds, []).append({"timestamp": row.timestamp, "value": row.value})
    result = None
    if rows or histogram:
        result = AnalysisResult.model_validate({
            "mode": parameters.mode,
            "components": parameters.components,
            "title": "Vector velocidad" if len(parameters.components) > 1 else parameters.components[0].upper(),
            "sample_count": metadata.get("sample_count", 0),
            "data_start": parameters.start_datetime,
            "data_end": metadata.get("data_end", rows[-1].timestamp),
            "histogram": histogram.model_dump(mode="json") if histogram else None,
            "recurrence": None,
            "windows": [
                WindowSeries(window=window, points=points).model_dump(mode="json")
                for window, points in sorted(grouped.items())
            ],
        })

    return AnalysisResponse(
        id=analysis.id,
        filename=analysis.original_filename,
        mode=parameters.mode,
        components=parameters.components,
        data_start=parameters.start_datetime,
        data_end=metadata.get("data_end"),
        sample_count=metadata.get("sample_count"),
        parameters=parameters,
        status=analysis.status,
        progress=analysis.progress,
        error=analysis.error_message,
        result=result,
        tags=analysis_tags(analysis),
    )


@app.delete("/api/analyses/{analysis_id}", status_code=204)
def delete_analysis(analysis_id: str, database: Session = Depends(get_db)) -> Response:
    analysis = database.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Análisis no encontrado")
    source_path = Path(analysis.file_path)
    database.delete(analysis)
    database.commit()
    resolved_source = source_path.resolve()
    if MEDIA_DIR.resolve() in resolved_source.parents:
        resolved_source.unlink(missing_ok=True)
    return Response(status_code=204)


@app.get("/api/analyses", response_model=list[AnalysisListItem])
def list_analyses(
    start_date: str | None = None,
    end_date: str | None = None,
    status: str | None = None,
    tag: str | None = None,
    tags: str | None = None,
    database: Session = Depends(get_db),
) -> list[AnalysisListItem]:
    query = database.query(Analysis).order_by(
        Analysis.parameters["start_datetime"].astext.desc(),
        Analysis.created_at.desc(),
    )
    if start_date:
        try:
            query = query.filter(Analysis.parameters["start_datetime"].astext >= start_date)
        except ValueError as error:
            raise HTTPException(status_code=422, detail="start_date debe tener formato YYYY-MM-DD") from error
    if end_date:
        try:
            inclusive_end = date.fromisoformat(end_date) + timedelta(days=1)
            query = query.filter(Analysis.parameters["start_datetime"].astext < inclusive_end.isoformat())
        except ValueError as error:
            raise HTTPException(status_code=422, detail="end_date debe tener formato YYYY-MM-DD") from error
    if status in {"pending", "running", "completed", "failed"}:
        query = query.filter(Analysis.status == status)
    selected_tags = [value.strip().lower() for value in (tags or tag or "").split(",") if value.strip()]
    if selected_tags:
        query = query.filter(Analysis.tags.any(func.lower(Tag.name).in_(selected_tags)))
    items = []
    for item in query.limit(100).all():
        parameters = parse_analysis_parameters(item)
        metadata = (item.parameters or {}).get("result_metadata", {})
        items.append(AnalysisListItem(
            id=item.id,
            filename=item.original_filename,
            mode=parameters.mode,
            components=parameters.components,
            status=item.status,
            progress=item.progress,
            data_start=parameters.start_datetime,
            data_end=metadata.get("data_end"),
            sample_count=metadata.get("sample_count"),
            created_at=item.created_at,
            tags=analysis_tags(item),
        ))
    return items


@app.get("/api/workers", response_model=list[WorkerItem])
def list_workers(database: Session = Depends(get_db)) -> list[WorkerItem]:
    items = database.query(Analysis).filter(Analysis.status.in_(["pending", "running"])).order_by(Analysis.created_at.desc()).all()
    return [
        WorkerItem(
            id=item.id,
            filename=item.original_filename,
            status=item.status,
            progress=item.progress,
            parameters=parse_analysis_parameters(item),
            created_at=item.created_at,
        )
        for item in items
    ]


@app.get("/api/analyses/{analysis_id}/task", response_model=AnalysisTaskResponse)
def get_task_status(analysis_id: str, database: Session = Depends(get_db)) -> AnalysisTaskResponse:
    analysis = database.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(status_code=404, detail="Análisis no encontrado")
    return AnalysisTaskResponse(
        status=analysis.status,
        progress=analysis.progress,
        error=analysis.error_message,
    )
