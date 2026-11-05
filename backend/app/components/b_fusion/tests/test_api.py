import importlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.components.b_fusion.service import FusionService, read_pipeline_state
from app.platform_services.monitoring.influx import InfluxReader
from tests.monitoring.fakes import FakeClient

# the package re-exports `router` (the APIRouter), which shadows the submodule name
router_module = importlib.import_module("app.components.b_fusion.router")

T1 = datetime(2026, 10, 20, 12, 0, tzinfo=timezone.utc)
T0 = T1 - timedelta(days=2)


def make_app(client: FakeClient, state_file: Path) -> TestClient:
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/v1/b_fusion")
    router_module._cache().clear()
    svc = FusionService(InfluxReader(client, "cadenceguard"), "fused_features", state_file)
    router_module._service = lambda: svc  # type: ignore[assignment]
    return TestClient(app)


@pytest.fixture(autouse=True)
def restore_service():
    original = router_module._service
    yield
    router_module._service = original
    router_module._cache().clear()


def responder(q: str, p: dict) -> list[dict[str, Any]]:
    if "last()" in q:
        return [
            {"_time": T1, "_field": "pump_stress_index", "fv": "v2", "data_source": "live"},
            {"_time": T1 - timedelta(minutes=5), "_field": "pH", "fv": "v2", "data_source": "live"},
            {"_time": T0, "_field": "pump_stress_index", "fv": "v1", "data_source": "live"},
        ]
    meta = {"result": "_result", "table": 0, "site": "badulla", "pump_id": "P1", "data_source": "live", "fv": p.get("fv")}
    rows = [
        {**meta, "_time": T1 - timedelta(minutes=5), "pump_stress_index": 0.5, "psi_available": True, "pH": 7.1},
        {**meta, "_time": T1, "pump_stress_index": 1.25, "psi_available": True, "placeholder_pump_id": False},
    ]
    if "limit(" in q:
        rows = [{**r, "accel_x_mean": 0.01} for r in reversed(rows)]
    return rows


def test_window_uses_newest_version_and_ends_at_its_newest_bin(tmp_path: Path) -> None:
    fake = FakeClient(responder)
    r = make_app(fake, tmp_path / "none.json").get("/api/v1/b_fusion/window?pump_id=P1&hours=24")
    assert r.status_code == 200
    body = r.json()
    assert body["fv"] == "v2"
    assert body["feature_versions"] == ["v2", "v1"]
    assert body["data_sources"] == ["live"]
    assert body["pipeline"] is None
    assert len(body["times"]) == 2
    cols = body["columns"]
    assert cols["pump_stress_index"] == [0.5, 1.25]
    assert cols["psi_available"] == [True, True]
    assert cols["pH"] == [7.1, None]  # absent stays absent, never 0
    assert "water_aggression_index" not in cols  # never written -> not listed
    rows_q, params = fake.api.calls[1]
    assert params["fv"] == "v2"
    assert params["start"] == (T1 - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert "pivot(" in rows_q and "group()" not in rows_q


def test_window_without_data_is_empty_not_an_error(tmp_path: Path) -> None:
    r = make_app(FakeClient(lambda q, p: []), tmp_path / "none.json").get("/api/v1/b_fusion/window?pump_id=P1")
    assert r.status_code == 200
    body = r.json()
    assert body["fv"] is None and body["newest"] is None and body["times"] == []


def test_table_is_newest_first_with_every_field(tmp_path: Path) -> None:
    fake = FakeClient(responder)
    r = make_app(fake, tmp_path / "none.json").get("/api/v1/b_fusion/table?pump_id=P1&fv=v1&limit=2")
    assert r.status_code == 200
    body = r.json()
    assert body["fv"] == "v1"
    assert "accel_x_mean" in body["columns"] and body["columns"] == sorted(body["columns"])
    times = [row["t"] for row in body["rows"]]
    assert times == sorted(times, reverse=True)
    assert fake.api.calls[1][1]["n"] == "2"


def test_invalid_input_is_422_and_never_reaches_influx(tmp_path: Path) -> None:
    fake = FakeClient(responder)
    c = make_app(fake, tmp_path / "none.json")
    for url in (
        '/api/v1/b_fusion/window?pump_id=P1")%20|>%20drop(',
        "/api/v1/b_fusion/window?pump_id=P1&fv=v1%22",
        "/api/v1/b_fusion/window?pump_id=P1&hours=500",
    ):
        assert c.get(url).status_code == 422, url
    assert fake.api.calls == []


def test_pipeline_state_file_is_reported(tmp_path: Path) -> None:
    path = tmp_path / "pipeline_state_live.json"
    path.write_text(json.dumps({"next_start": "2026-10-20T12:05:00+00:00"}))
    state = read_pipeline_state(path)
    assert state is not None and state.next_start == T1 + timedelta(minutes=5)
    assert read_pipeline_state(tmp_path / "missing.json") is None
