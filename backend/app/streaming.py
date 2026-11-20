from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl

from .schemas import AnalysisOptions, DataPoint
from .services import SAMPLES_PER_SECOND, selected_value, turbulence_index

BATCH_SIZE = 5000


def stream_result_batches(
    path: str | Path,
    options: AnalysisOptions,
    progress: Callable[[int], None] | None = None,
    batch_size: int = BATCH_SIZE,
    total_samples: int | None = None,
) -> Iterator[tuple[list[tuple[int, DataPoint]], int]]:
    """Read the workbook incrementally and yield database-sized result batches."""
    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    sheet = workbook.active
    buffers = {window: [] for window in options.windows}
    batch: list[tuple[int, DataPoint]] = []
    sample_count = 0
    emitted_points = 0
    last_progress = -1

    try:
        for row in sheet.iter_rows(values_only=True):
            u, v, w = (float(row[position]) for position in range(3))
            value = selected_value(u, v, w, options.components)
            sample_count += 1

            for window in options.windows:
                buffer = buffers[window]
                buffer.append(value)
                group_size = window * SAMPLES_PER_SECOND
                if len(buffer) < group_size:
                    continue

                index = turbulence_index(buffer)
                if index is not None:
                    group_start = sample_count - group_size
                    timestamp = options.start_datetime + timedelta(
                        seconds=group_start / SAMPLES_PER_SECOND
                    )
                    batch.append((window, DataPoint(timestamp=timestamp, value=index)))
                    emitted_points += 1
                buffer.clear()

                if len(batch) >= batch_size:
                    yield batch, sample_count
                    batch = []

            if progress and total_samples and sample_count % 10000 == 0:
                current_progress = min(99, round(sample_count * 100 / total_samples))
                if current_progress != last_progress:
                    progress(current_progress)
                    last_progress = current_progress

        if batch:
            yield batch, sample_count
        if emitted_points == 0:
            raise ValueError("No hay datos suficientes para las ventanas seleccionadas")
        if progress:
            progress(100)
    finally:
        workbook.close()
