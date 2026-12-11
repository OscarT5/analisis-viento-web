from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Component = Literal["u", "v", "w"]
AnalysisMode = Literal["graphic", "histogram", "recurrence", "spectrum", "moments"]
FrequencyMode = Literal["frequency", "relative"]
MomentsSource = Literal["components", "calculated"]
PositiveInt = Annotated[int, Field(gt=0)]


class TagCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")

    @field_validator("name")
    @classmethod
    def normalize_name(cls, name: str) -> str:
        normalized = name.strip()
        if not normalized:
            raise ValueError("La etiqueta no puede estar vacía")
        return normalized


class TagResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color: str


class AnalysisOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AnalysisMode = "graphic"
    components: list[Component] = Field(min_length=1, max_length=3)
    start_datetime: datetime
    moments_source: MomentsSource = "components"
    windows: list[PositiveInt] = Field(default_factory=lambda: [1, 30, 60], min_length=1)
    frequency: FrequencyMode = "frequency"
    recurrence_lag: int = Field(default=1, ge=1, le=9999)
    recurrence_repetitions: int = Field(default=2, ge=1, le=50)
    average_seconds: int = Field(default=1, ge=1, le=3600)
    recurrence_hours: int = Field(default=0, ge=0, le=999999)
    tags: list[str] = Field(default_factory=list)

    @field_validator("components")
    @classmethod
    def normalize_components(cls, components: list[Component]) -> list[Component]:
        order = {"u": 0, "v": 1, "w": 2}
        return sorted(set(components), key=lambda component: order[component])

    @field_validator("windows")
    @classmethod
    def normalize_windows(cls, windows: list[int]) -> list[int]:
        return sorted(set(windows))

    @field_validator("tags", mode="before")
    @classmethod
    def normalize_tags(cls, tags: list[str] | None) -> list[str]:
        if not tags:
            return []
        normalized = []
        for tag in tags:
            value = str(tag).strip()
            if value and value.casefold() not in {item.casefold() for item in normalized}:
                normalized.append(value)
        return normalized

class ValidationReport(BaseModel):
    valid: bool
    missing: dict[Component, int]
    non_numeric: dict[Component, int]
    invalid_rows: list[int]
    total_rows: int


class DataPoint(BaseModel):
    timestamp: datetime
    value: float


class WindowSeries(BaseModel):
    window: int
    points: list[DataPoint]


class PlotSeries(BaseModel):
    name: str
    x: list[float]
    y: list[float]


class HistogramResult(BaseModel):
    bins: list[float]
    series: list[PlotSeries]


class SpectrumResult(BaseModel):
    spectrum: list[PlotSeries]
    decomposition: list[PlotSeries]


class MomentDay(BaseModel):
    date: datetime
    sample_count: int = Field(ge=0)
    sum_v: float | None = None
    sum_v2: float | None = None
    sum_v3: float | None = None
    sum_v4: float | None = None


class MomentsResult(BaseModel):
    days: list[MomentDay]


class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AnalysisMode
    components: list[Component]
    title: str
    sample_count: int = Field(ge=0)
    data_start: datetime
    data_end: datetime
    windows: list[WindowSeries]
    histogram: HistogramResult | None = None
    recurrence: list[PlotSeries] | None = None
    spectrum: SpectrumResult | None = None
    moments: MomentsResult | None = None


class AnalysisCreateResponse(BaseModel):
    id: str
    task_id: str
    status: Literal["pending"]


class AnalysisResponse(BaseModel):
    id: str
    filename: str
    mode: AnalysisMode
    components: list[Component]
    data_start: datetime
    data_end: datetime | None = None
    sample_count: int | None = Field(default=None, ge=0)
    parameters: AnalysisOptions
    status: Literal["pending", "running", "completed", "failed"]
    progress: int = Field(ge=0, le=100)
    error: str | None = None
    result: AnalysisResult | None = None
    tags: list[TagResponse] = Field(default_factory=list)


class AnalysisTaskResponse(BaseModel):
    status: Literal["pending", "running", "completed", "failed"]
    progress: int = Field(ge=0, le=100)
    error: str | None = None


class AnalysisExportRequest(BaseModel):
    analysis_ids: list[str] = Field(min_length=1, max_length=100)
    format: Literal["xlsx", "csv"] = "xlsx"
    include_timestamps: bool = True
    include_headers: bool = True
    include_average_and_daily_sheets: bool = True


class ExportJobResponse(BaseModel):
    id: str
    status: Literal["pending", "running", "completed", "failed"]
    filename: str
    created_at: datetime
    error: str | None = None
    download_url: str | None = None


class AnalysisListItem(BaseModel):
    id: str
    filename: str
    mode: AnalysisMode
    components: list[Component]
    status: Literal["pending", "running", "completed", "failed"]
    progress: int = Field(ge=0, le=100)
    data_start: datetime
    data_end: datetime | None = None
    sample_count: int | None = Field(default=None, ge=0)
    created_at: datetime
    tags: list[TagResponse] = Field(default_factory=list)


class WorkerItem(BaseModel):
    id: str
    filename: str
    status: Literal["pending", "running", "completed", "failed"]
    progress: int = Field(ge=0, le=100)
    parameters: AnalysisOptions
    created_at: datetime


class HealthResponse(BaseModel):
    status: Literal["ok"]
