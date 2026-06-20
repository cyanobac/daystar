"""Pydantic response schemas for the API layer."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

type Scalar = int | float
type SeriesItem = int | float | None


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PermissiveModel(BaseModel):
    model_config = ConfigDict(extra="allow")


class HealthResponse(StrictModel):
    """Response contract for the readiness endpoint."""

    status: Literal["ok"]
    database: Literal["up"]
    version: str


class Sources(StrictModel):
    oura: bool
    apple: bool
    stress: bool


class Series(StrictModel):
    start: datetime | None
    interval_seconds: float | None
    items: list[SeriesItem]
    source: str | None


class SleepSeries(PermissiveModel):
    hr: Series | None
    hrv: Series | None
    motion: Series | None
    stages: Series | None


class SessionSeries(PermissiveModel):
    hr: Series | None
    hrv: Series | None
    motion: Series | None


class WorkoutSeries(PermissiveModel):
    splits: Any | None
    hr: Series | None


class SleepDTO(PermissiveModel):
    id: str
    source_day: date | None
    source: str | None
    session_type: str | None
    start: datetime | None
    end: datetime | None
    durations: dict[str, int | None]
    metrics: dict[str, Any]
    series: SleepSeries


class SessionDTO(PermissiveModel):
    id: str
    source_day: date | None
    type: str | None
    start: datetime | None
    end: datetime | None
    mood: str | None
    metrics: dict[str, Any]
    series: SessionSeries


class WorkoutDTO(PermissiveModel):
    id: str
    source_day: date | None
    type: str | None
    start: datetime | None
    end: datetime | None
    distance_mi: Scalar | None
    pace_min_per_mile: Scalar | None
    metrics: dict[str, Any]
    series: WorkoutSeries


class FoodEventDTO(PermissiveModel):
    id: int | str
    start: datetime | None
    end: datetime | None
    qty: Scalar | None
    details: str | None
    food: dict[str, Any]


class FoodTypeDTO(StrictModel):
    """One catalog entry, mirroring the bundle's nested food shape.

    (``food_name`` → ``name``, ``food_type`` → ``type`` — see
    ``bundler/normalize.py:normalize_food_event``.)
    """

    id: int
    name: str
    type: str
    qualifiers: str | None
    score: int


class FoodCreateRequest(StrictModel):
    """Request body for logging one food event against the catalog."""

    start_ts: datetime
    food_id: int
    qty: int
    details: str | None = None


class WorkTypeDTO(StrictModel):
    """One work-type catalog entry, mirroring the bundle's nested work_type.

    (``item`` → ``name``, ``details`` → ``description`` — see
    ``bundler/normalize.py:normalize_work_session``.)
    """

    id: int
    name: str
    description: str | None


class WorkCreateRequest(StrictModel):
    """Request body for logging one work session against the catalog.

    ``end_ts`` is optional — a missing end models an open/ongoing session
    (the column is nullable).
    """

    start_ts: datetime
    end_ts: datetime | None = None
    type_id: int
    details: str | None = None


class NoteDTO(PermissiveModel):
    id: int | str
    timestamp: datetime | None
    note_id: int | str | None
    note_type: str | None
    text: str | None


class NoteCreateRequest(StrictModel):
    """Request body for logging one note.

    ``note_type`` is the period label (mapped to the stored TINYINT by the
    router); ``content`` is the note body (``note_content.content`` is a
    ``VARCHAR(240)``).
    """

    ts: datetime
    note_type: Literal["day", "week", "month", "year"]
    content: str = Field(min_length=1, max_length=240)


class WorkSessionDTO(PermissiveModel):
    id: int | str
    start: datetime | None
    end: datetime | None
    details: str | None
    work_type: dict[str, Any]


class SleepBlock(StrictModel):
    all: list[SleepDTO]
    primary_id: str | None
    nap_ids: list[str]
    carryover_ids: list[str]


class DailyHrSample(StrictModel):
    timestamp: datetime | None
    bpm: Scalar | None
    source: str | None


class StressSample(StrictModel):
    timestamp: datetime | None
    zone: str | None
    source: str | None


class Timeseries(StrictModel):
    daily_hr_samples: list[DailyHrSample]
    stress_samples: list[StressSample]


class SummaryWindow(StrictModel):
    start: datetime | None
    end: datetime | None


class SummarySleepStageMinutes(StrictModel):
    deep: int | None
    rem: int | None
    light: int | None
    awake: int | None


class SummarySleep(StrictModel):
    has_primary: bool
    primary_minutes: int | None
    primary_window: SummaryWindow | None
    primary_stage_minutes: SummarySleepStageMinutes | None
    primary_efficiency: Scalar | None
    primary_avg_hr: Scalar | None
    primary_avg_hrv: Scalar | None
    primary_lowest_hr: Scalar | None
    nap_count: int
    nap_minutes: int
    carryover_count: int


class SummaryCount(StrictModel):
    count: int


class SummaryCountWithMinutes(StrictModel):
    count: int
    total_minutes: int


class SummaryWorkouts(StrictModel):
    count: int
    total_minutes: int
    total_distance_mi: Scalar


class SummaryStats(StrictModel):
    min: Scalar | None
    max: Scalar | None
    avg: Scalar | None
    observation_count: int
    sources: list[str]


class SummaryPhysiology(StrictModel):
    daily_hr_sample_count: int
    hr: SummaryStats
    hrv: SummaryStats
    hrv_sdnn_daily: Scalar | None


class SummaryStressZoneMinutes(StrictModel):
    stressed: int
    engaged: int
    relaxed: int
    restored: int


class SummaryStress(StrictModel):
    sample_count: int
    coverage_minutes: int
    zone_minutes: SummaryStressZoneMinutes
    dominant_zone: str | None
    transition_count: int


class Summary(StrictModel):
    sources: Sources
    sleep: SummarySleep
    sessions: SummaryCountWithMinutes
    workouts: SummaryWorkouts
    meals: SummaryCount
    coffee: SummaryCount
    notes: SummaryCount
    work: SummaryCountWithMinutes
    physiology: SummaryPhysiology
    stress: SummaryStress


class MetricsBlock(StrictModel):
    oura: dict[str, Any] | None
    apple: dict[str, Any] | None
    derived: dict[str, Any] | None


class BundleResponse(StrictModel):
    bundle_version: Literal["v1"]
    generated_at: datetime
    day: date
    day_start: datetime
    day_end: datetime
    sources: Sources
    sleep: SleepBlock
    sessions: list[SessionDTO]
    workouts: list[WorkoutDTO]
    meals: list[FoodEventDTO]
    coffee: list[FoodEventDTO]
    notes: list[NoteDTO]
    work: list[WorkSessionDTO]
    metrics: MetricsBlock
    timeseries: Timeseries
    summary: Summary


class DayIndexEntry(StrictModel):
    date: date
    sources: Sources


class EnsureRequest(StrictModel):
    """Body for POST /days/{day}/ensure."""

    force: bool = False


class EnsureStatusResponse(StrictModel):
    """Status of the on-demand assemble+import job for one circadian day."""

    day: date
    status: Literal["idle", "running", "done", "error"]
    fetched: list[str] = Field(default_factory=list)
    sources: Sources | None = None
    error: str | None = None
    errors: dict[str, str] = Field(default_factory=dict)
    started_at: datetime | None = None
    finished_at: datetime | None = None
