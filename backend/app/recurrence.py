from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path

import openpyxl

from .schemas import AnalysisOptions
from .services import SAMPLES_PER_SECOND, selected_value

BATCH_SIZE = 5000


def stream_recurrence_batches(
    path: str | Path,
    options: AnalysisOptions,
    progress: Callable[[int], None] | None = None,
    total_samples: int | None = None,
    batch_size: int = BATCH_SIZE,
) -> Iterator[tuple[list[tuple], int]]:
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    samples_read = 0
    seconds_seen = 0
    point_index = 0
    sample_buffer: list[float] = []
    seconds_buffer: list[float] = []
    history: list[float] = []
    batch: list[tuple] = []
    max_seconds = options.recurrence_hours * 3600 if options.recurrence_hours else None
    lag_points = [
        max(1, round(options.recurrence_lag * repetition / options.average_seconds))
        for repetition in range(1, options.recurrence_repetitions + 1)
    ]

    def emit_point(value: float):
        nonlocal point_index, batch
        timestamp = options.start_datetime + timedelta(
            seconds=point_index * options.average_seconds
        )
        for repetition, lag in enumerate(lag_points, start=1):
            displaced = history[-lag] if len(history) >= lag else 0.0
            batch.append((timestamp, repetition, value, displaced))
        history.append(value)
        point_index += 1

    def flush_seconds(force: bool = False):
        nonlocal seconds_buffer
        if len(seconds_buffer) >= options.average_seconds or (force and seconds_buffer):
            emit_point(sum(seconds_buffer) / len(seconds_buffer))
            seconds_buffer = []

    try:
        for row in sheet.iter_rows(values_only=True):
            if max_seconds is not None and seconds_seen >= max_seconds:
                break
            u, v, w = (float(row[position]) for position in range(3))
            sample_buffer.append(selected_value(u, v, w, options.components))
            samples_read += 1
            if len(sample_buffer) < SAMPLES_PER_SECOND:
                continue

            seconds_buffer.append(sum(sample_buffer) / len(sample_buffer))
            sample_buffer = []
            seconds_seen += 1
            flush_seconds()
            if len(batch) >= batch_size:
                yield batch, samples_read
                batch = []
            if progress and total_samples and samples_read % 10000 == 0:
                progress(min(99, round(samples_read * 100 / total_samples)))

        if sample_buffer:
            seconds_buffer.append(sum(sample_buffer) / len(sample_buffer))
        flush_seconds(force=True)
        if batch:
            yield batch, samples_read
        if progress:
            progress(100)
    finally:
        workbook.close()
