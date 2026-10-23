import base64
import importlib
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from urllib3.exceptions import NewConnectionError

from app.core.basic_auth import BasicAuthMiddleware
from app.platform_services.monitoring.influx import InfluxReader
from app.platform_services.monitoring.service import MonitoringService

from .fakes import FakeClient, RaisingClient

# the package re-exports `router` (the APIRouter), which shadows the submodule name
router_module = importlib.import_module("app.platform_services.monitoring.router")


def make_app(client: FakeClient) -> TestClient:
    app = FastAPI()
    app.include_router(router_module.router, prefix="/api/v1/monitoring")
    router_module._service.cache_clear()
    router_module._cache().clear()
    svc = MonitoringService(InfluxReader(client, "cadenceguard"), "pumps", "fused_features")
    router_module._service = lambda: svc  # type: ignore[assignment]
    return TestClient(app)


@pytest.fixture(autouse=True)
def restore_service():
    original = router_module._service
    yield
    router_module._service = original
    router_module._cache().clear()


def test_invalid_input_is_a_readable_422_and_never_reaches_influx() -> None:
    fake = FakeClient(lambda q, p: [])
    c = make_app(fake)
    for url in (
        '/api/v1/monitoring/latest?pump_id=demo")%20|>%20drop(',
        "/api/v1/monitoring/series?measurement=mech&pump_id=demo&fields=temp_c&start=-1x",
        "/api/v1/monitoring/series?measurement=nope&pump_id=demo&fields=temp_c",
        "/api/v1/monitoring/series?measurement=mech&pump_id=demo&fields=a,b,c,d,e,f,g,h,i",
    ):
        r = c.get(url)
        assert r.status_code == 422, url
        assert isinstance(r.json()["detail"], str)
    assert fake.api.calls == []


def test_influx_down_gives_503_without_stack_trace() -> None:
    c = make_app(RaisingClient(NewConnectionError(None, "refused")))  # type: ignore[arg-type]
    r = c.get("/api/v1/monitoring/pumps")
    assert r.status_code == 503
    assert "unreachable" in r.json()["detail"]
    assert "Traceback" not in r.text


def test_series_endpoint_shape() -> None:
    from datetime import datetime, timezone

    t = datetime.now(timezone.utc)
    fake = FakeClient(lambda q, p: [{"_field": "temp_c", "_time": t, "_value": 30.0}])
    c = make_app(fake)
    r = c.get("/api/v1/monitoring/series?measurement=mech&pump_id=demo&fields=temp_c&start=-15m")
    assert r.status_code == 200
    body = r.json()
    assert body["window"] == "30s"
    assert body["series"]["temp_c"][0]["v"] == 30.0
    assert body["series"]["temp_c"][0]["t"].endswith("Z")


def test_responses_are_cached_briefly() -> None:
    fake = FakeClient(lambda q, p: [])
    c = make_app(fake)
    c.get("/api/v1/monitoring/latest?pump_id=demo")
    c.get("/api/v1/monitoring/latest?pump_id=demo")
    assert len(fake.api.calls) == 1


def test_features_meta_covers_every_field() -> None:
    meta = json.loads(Path(router_module.META_PATH).read_text(encoding="utf-8"))
    fields = meta["fields"]
    mech = [k for k, v in fields.items() if v["measurement"] == "mech" and not v["derived"]]
    water = [k for k, v in fields.items() if v["measurement"] == "water" and not v["derived"]]
    assert len(mech) == 54 and len(water) == 25
    assert fields["current_rms_raw"]["unit"] == "counts"  # never amps
    assert all(v["description"] and v["family"] in meta["families"] for v in fields.values())
    c = make_app(FakeClient(lambda q, p: []))
    assert c.get("/api/v1/monitoring/meta/features").status_code == 200


def test_basic_auth_middleware() -> None:
    app = FastAPI()

    @app.get("/x")
    def x() -> dict:
        return {"ok": True}

    @app.get("/health")
    def h() -> dict:
        return {"status": "ok"}

    app.add_middleware(BasicAuthMiddleware, username="u", password="p")
    c = TestClient(app)
    assert c.get("/x").status_code == 401
    assert c.get("/health").status_code == 200
    bad = base64.b64encode(b"u:wrong").decode()
    assert c.get("/x", headers={"Authorization": f"Basic {bad}"}).status_code == 401
    good = base64.b64encode(b"u:p").decode()
    assert c.get("/x", headers={"Authorization": f"Basic {good}"}).json() == {"ok": True}
