import math
from collections.abc import Callable, Iterable
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl
import numpy as np

from .schemas import AnalysisOptions, AnalysisResult, DataPoint, HistogramResult, PlotSeries, SpectrumResult, ValidationReport, WindowSeries

SAMPLES_PER_SECOND = 10
VALID_WINDOWS = (1, 30, 60, 300, 600)


def validate_excel(path: str | Path) -> ValidationReport:
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    missing = {component: 0 for component in ("u", "v", "w")}
    non_numeric = {component: 0 for component in ("u", "v", "w")}
    invalid_rows: list[int] = []
    total_rows = 0

    for index, row in enumerate(sheet.iter_rows(values_only=True)):
        total_rows += 1
        values = {
            "u": row[0] if len(row) > 0 else None,
            "v": row[1] if len(row) > 1 else None,
            "w": row[2] if len(row) > 2 else None,
        }
        invalid = False
        for component, value in values.items():
            if value is None:
                missing[component] += 1
                invalid = True
            else:
                try:
                    float(value)
                except (TypeError, ValueError):
                    non_numeric[component] += 1
                    invalid = True
        if invalid and len(invalid_rows) < 10:
            invalid_rows.append(index + 1)

    workbook.close()
    return ValidationReport(
        valid=not invalid_rows,
        total_rows=total_rows,
        missing=missing,
        non_numeric=non_numeric,
        invalid_rows=invalid_rows,
    )


def turbulence_index(values: list[float]) -> float | None:
    absolute = [abs(value) for value in values]
    if not absolute:
        return None
    average = sum(absolute) / len(absolute)
    if average == 0:
        return None
    deviation = math.sqrt(sum((value - average) ** 2 for value in absolute) / len(absolute))
    return deviation / average


def selected_value(u: float, v: float, w: float, components: list[str]) -> float:
    values = {"u": u, "v": v, "w": w}
    if len(components) == 1:
        return values[components[0]]
    return math.sqrt(sum(values[component] ** 2 for component in components))


def read_values(path: str | Path, components: list[str]) -> list[float]:
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    values: list[float] = []
    for index, row in enumerate(sheet.iter_rows(values_only=True)):
        u, v, w = (float(row[position]) for position in range(3))
        values.append(selected_value(u, v, w, components))
    workbook.close()
    return values


def calculate_by_window(
    values: Iterable[float],
    windows: list[int],
    start_datetime: datetime,
    progress: Callable[[int], None] | None = None,
) -> dict[int, list[DataPoint]]:
    buffers = {window: [] for window in windows}
    result = {window: [] for window in windows}
    values = list(values)
    total = max(1, sum(len(values) // (window * SAMPLES_PER_SECOND) for window in windows))
    completed = 0

    for sample_index, value in enumerate(values):
        for window in windows:
            buffer = buffers[window]
            buffer.append(value)
            group_size = window * SAMPLES_PER_SECOND
            if len(buffer) >= group_size:
                index = turbulence_index(buffer)
                if index is not None:
                    group_start = sample_index - group_size + 1
                    timestamp = start_datetime + timedelta(seconds=group_start / SAMPLES_PER_SECOND)
                    result[window].append(DataPoint(timestamp=timestamp, value=index))
                buffer.clear()
                completed += 1
                if progress:
                    progress(min(100, round(completed * 100 / total)))

    if not any(result.values()):
        raise ValueError("No hay datos suficientes para las ventanas seleccionadas")
    return result


def histogram(result: dict[int, list[DataPoint]], relative: bool) -> HistogramResult:
    values = [point.value for series in result.values() for point in series]
    if not values:
        return HistogramResult(bins=[], series=[])
    minimum, maximum = min(values), max(values)
    if minimum == maximum:
        edges = [minimum - 0.5, maximum + 0.5]
    else:
        count = max(5, min(20, int(math.sqrt(len(values)))))
        step = (maximum - minimum) / count
        edges = [minimum + step * index for index in range(count + 1)]

    series = []
    for window in sorted(result):
        values_for_window = [point.value for point in result[window]]
        counts = [0] * (len(edges) - 1)
        for value in values_for_window:
            index = min(len(counts) - 1, max(0, next((i for i in range(len(edges) - 1) if value < edges[i + 1]), len(counts) - 1)))
            counts[index] += 1
        if relative and values_for_window:
            counts = [count / len(values_for_window) for count in counts]
        series.append(PlotSeries(name=f"{window}s", x=edges[:-1], y=counts))
    return HistogramResult(bins=edges, series=series)


def recurrence(values: list[float], lag_seconds: int, repetitions: int, average_seconds: int) -> list[PlotSeries]:
    step = lag_seconds * SAMPLES_PER_SECOND
    average_step = max(1, average_seconds * SAMPLES_PER_SECOND)
    smoothed = [sum(values[i:i + average_step]) / len(values[i:i + average_step]) for i in range(0, len(values), average_step) if values[i:i + average_step]]
    points = []
    for repetition in range(1, repetitions + 1):
        lag = max(1, (step * repetition) // average_step)
        points.append(PlotSeries(name=f"Desfase {lag_seconds * repetition}s", x=smoothed[:-lag], y=smoothed[lag:]))
    return points


def spectrum_analysis(values: list[float]) -> SpectrumResult:
    if len(values) < 4:
        raise ValueError("Se necesitan al menos 4 datos para calcular el espectro de Fourier")

    signal = np.asarray(values, dtype=float)
    centered = signal - signal.mean()
    sample_rate = SAMPLES_PER_SECOND
    frequencies = np.fft.rfftfreq(len(centered), d=1 / sample_rate)
    transform = np.fft.rfft(centered * np.hanning(len(centered)))
    power = (np.abs(transform) ** 2) / (sample_rate * np.sum(np.hanning(len(centered)) ** 2))
    valid = frequencies > 0
    periods = 1 / frequencies[valid]
    powers = power[valid]
    max_points = 4096
    if len(periods) > max_points:
        indices = np.linspace(0, len(periods) - 1, max_points, dtype=int)
        periods, powers = periods[indices], powers[indices]

    raw_transform = np.fft.rfft(centered)
    raw_frequencies = np.fft.rfftfreq(len(centered), d=1 / sample_rate)
    bands = (
        ("Escala micro (0–10 min)", raw_frequencies >= 1 / 600),
        ("Brecha Van der Hoven (10 min–2 h)", (raw_frequencies >= 1 / 7200) & (raw_frequencies < 1 / 600)),
        ("Escala macro (>2 h)", (raw_frequencies > 0) & (raw_frequencies < 1 / 7200)),
    )
    time = np.arange(len(centered)) / sample_rate
    decomposition = [
        PlotSeries(
            name=name,
            x=time[::max(1, len(time) // 2000)].tolist(),
            y=np.fft.irfft(raw_transform * mask, n=len(centered))[::max(1, len(time) // 2000)].tolist(),
        )
        for name, mask in bands
        if mask.any()
    ]
    return SpectrumResult(
        spectrum=[PlotSeries(name="PSD · espectro de Van der Hoven", x=periods.tolist(), y=powers.tolist())],
        decomposition=decomposition,
    )


def run_analysis(
    path: str,
    options: AnalysisOptions,
    progress: Callable[[int], None] | None = None,
) -> AnalysisResult:
    values = read_values(path, options.components)
    result = calculate_by_window(values, options.windows, options.start_datetime, progress)
    ordered_windows = [
        WindowSeries(window=window, points=result[window])
        for window in sorted(result, key=int)
    ]
    data_end = options.start_datetime + timedelta(
        seconds=max(0, len(values) - 1) / SAMPLES_PER_SECOND
    )
    return AnalysisResult(
        mode=options.mode,
        components=options.components,
        title="Vector velocidad" if len(options.components) > 1 else options.components[0].upper(),
        sample_count=len(values),
        data_start=options.start_datetime,
        data_end=data_end,
        windows=ordered_windows,
        histogram=histogram(
            result,
            options.frequency == "relative",
        ) if options.mode == "histogram" else None,
        recurrence=recurrence(
            values,
            options.recurrence_lag,
            options.recurrence_repetitions,
            options.average_seconds,
        ) if options.mode == "recurrence" else None,
        spectrum=spectrum_analysis(values) if options.mode == "spectrum" else None,
    )
