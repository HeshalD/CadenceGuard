"""Response models for the b_fusion API (mirrored in frontend/src/modules/b-fusion/api.ts)."""

from datetime import datetime

from pydantic import BaseModel

Scalar = bool | float | str


class PipelineStateOut(BaseModel):
    """Resume point of the live pipeline, when it runs on the same machine as the API."""

    next_start: datetime | None
    file: str


class WindowOut(BaseModel):
    """The charted fields for one pump and feature version, at 5-minute resolution.

    The window ends at the newest bin Component B has written (not at "now"), so a
    stopped pipeline still shows its last `hours` of output. Values are columnar:
    `columns[field][i]` belongs to `times[i]`; null means the field was absent in
    that bin (never 0).
    """

    pump_id: str
    fv: str | None
    feature_versions: list[str]
    data_sources: list[str]
    hours: int
    bin_s: int
    newest: datetime | None
    start: datetime | None
    stop: datetime | None
    times: list[datetime]
    columns: dict[str, list[bool | float | None]]
    pipeline: PipelineStateOut | None
    generated_at: datetime


class TableRow(BaseModel):
    t: datetime
    values: dict[str, Scalar]


class TableOut(BaseModel):
    """The newest rows with every field Component B wrote (newest first)."""

    pump_id: str
    fv: str | None
    columns: list[str]
    rows: list[TableRow]
