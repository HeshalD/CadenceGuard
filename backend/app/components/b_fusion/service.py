"""Read-only views of Component B's output for the dashboard.

The pipeline itself (pipeline/streaming/) runs as its own process and writes the
fused_features bucket; this service only ever queries that bucket.
"""

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.platform_services.monitoring.influx import InfluxReader

from . import queries
from .schemas import PipelineStateOut, TableOut, TableRow, WindowOut

STATE_FILE = Path(__file__).with_name("pipeline") / "data" / "live" / "pipeline_state_live.json"

# Columns Flux adds to every record; everything else is a field.
_META = {"result", "table", "_time", "_start", "_stop", "_measurement", "site", "pump_id", "data_source", "fv"}


def _as_utc(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _clean(v: Any) -> bool | float | str | None:
    """Booleans stay booleans, numbers become floats, NaN/inf become absent."""
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, str):
        return v
    return None


def read_pipeline_state(path: Path = STATE_FILE) -> PipelineStateOut | None:
    """The live pipeline's resume point, if its state file is on this machine."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8")).get("next_start")
    except (OSError, ValueError, AttributeError):
        return None
    try:
        next_start = _as_utc(datetime.fromisoformat(str(raw).replace("Z", "+00:00"))) if raw else None
    except ValueError:
        next_start = None
    return PipelineStateOut(next_start=next_start, file=path.name)


class FusionService:
    def __init__(self, reader: InfluxReader, bucket: str, state_file: Path = STATE_FILE) -> None:
        self.reader = reader
        self.bucket = bucket
        self.state_file = state_file

    def _query(self, q: Any) -> list[dict[str, Any]]:
        return self.reader.query(q, bucket_label=self.bucket)

    def _versions(self, pump_id: str) -> tuple[list[str], list[str], dict[str, datetime]]:
        """(feature versions newest first, data sources, newest bin per version)."""
        newest: dict[str, datetime] = {}
        sources: set[str] = set()
        for r in self._query(queries.latest_query(self.bucket, pump_id)):
            fv, t = r.get("fv"), r.get("_time")
            if r.get("data_source"):
                sources.add(str(r["data_source"]))
            if fv is None or not isinstance(t, datetime):
                continue
            t = _as_utc(t)
            if fv not in newest or t > newest[fv]:
                newest[str(fv)] = t
        versions = sorted(newest, key=lambda v: newest[v], reverse=True)
        return versions, sorted(sources), newest

    def _pick(self, pump_id: str, fv: str | None) -> tuple[str | None, list[str], list[str], datetime | None]:
        versions, sources, newest = self._versions(pump_id)
        chosen = fv if fv is not None else (versions[0] if versions else None)
        return chosen, versions, sources, newest.get(chosen) if chosen else None

    def _rows(self, q: Any) -> dict[datetime, dict[str, Any]]:
        """Pivoted records merged by bin start (several series can share a bin)."""
        out: dict[datetime, dict[str, Any]] = {}
        for r in self._query(q):
            t = r.get("_time")
            if not isinstance(t, datetime):
                continue
            row = out.setdefault(_as_utc(t), {})
            for k, v in r.items():
                if k in _META:
                    continue
                c = _clean(v)
                if c is not None:
                    row[k] = c
        return out

    def window(self, pump_id: str, fv: str | None, hours: int) -> WindowOut:
        chosen, versions, sources, newest = self._pick(pump_id, fv)
        out = WindowOut(
            pump_id=pump_id,
            fv=chosen,
            feature_versions=versions,
            data_sources=sources,
            hours=hours,
            bin_s=int(queries.BIN.total_seconds()),
            newest=newest,
            start=None,
            stop=None,
            times=[],
            columns={},
            pipeline=read_pipeline_state(self.state_file),
            generated_at=datetime.now(timezone.utc),
        )
        if chosen is None or newest is None:
            return out
        # Same window as the Streamlit view: rows with time >= newest - hours.
        start, stop = newest - timedelta(hours=hours), newest + timedelta(seconds=1)
        rows = self._rows(queries.rows_query(self.bucket, pump_id, chosen, start, stop, queries.VIEW_FIELDS))
        times = sorted(rows)
        present = [f for f in queries.VIEW_FIELDS if any(f in rows[t] for t in times)]
        out.start, out.stop = start, newest + queries.BIN
        out.times = times
        out.columns = {
            f: [v if isinstance(v, (bool, float)) else None for v in (rows[t].get(f) for t in times)]
            for f in present
        }
        return out

    def table(self, pump_id: str, fv: str | None, hours: int, limit: int) -> TableOut:
        chosen, _, _, newest = self._pick(pump_id, fv)
        if chosen is None or newest is None:
            return TableOut(pump_id=pump_id, fv=chosen, columns=[], rows=[])
        start, stop = newest - timedelta(hours=hours), newest + timedelta(seconds=1)
        rows = self._rows(queries.rows_query(self.bucket, pump_id, chosen, start, stop, newest_first=limit))
        times = sorted(rows, reverse=True)[:limit]
        columns = sorted({k for t in times for k in rows[t]})
        return TableOut(
            pump_id=pump_id,
            fv=chosen,
            columns=columns,
            rows=[TableRow(t=t, values=rows[t]) for t in times],
        )
