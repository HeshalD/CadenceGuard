from datetime import datetime, timedelta, timezone

import pytest
from influxdb_client.rest import ApiException
from urllib3.exceptions import NewConnectionError

from app.platform_services.monitoring.influx import (
    BucketNotReadable,
    InfluxReader,
    InfluxUnauthorized,
    InfluxUnavailable,
)
from app.platform_services.monitoring.service import MonitoringService, summarise_messages
from app.platform_services.monitoring.validation import TimeRange

from .fakes import FakeClient, RaisingClient

T0 = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)


def service(responder, reachable: bool = True) -> tuple[MonitoringService, FakeClient]:
    client = FakeClient(responder, reachable)
    return MonitoringService(InfluxReader(client, "cadenceguard"), "pumps", "fused_features"), client


def recent(seconds_ago: float) -> datetime:
    return datetime.now(timezone.utc) - timedelta(seconds=seconds_ago)


def test_latest_keeps_missing_fields_missing_and_derives_values() -> None:
    t = recent(10)
    rows = [
        {"_measurement": "mech", "_field": "temp_c", "_value": 31.5, "_time": t},
        {"_measurement": "mech", "_field": "accel_x_std", "_value": 0.01, "_time": t},
        {"_measurement": "mech", "_field": "accel_y_std", "_value": 0.02, "_time": t},
        {"_measurement": "mech", "_field": "accel_z_std", "_value": 0.02, "_time": t},
        {"_measurement": "water", "_field": "ph_mv", "_value": 412.0, "_time": t},
        {"_measurement": "water", "_field": "ph_valid", "_value": True, "_time": t},
        {"_measurement": "water", "_field": "turbidity_mv", "_value": float("nan"), "_time": t},
    ]
    svc, _ = service(lambda q, p: rows)
    out = svc.latest("demo")
    assert out.is_simulated
    assert out.nodes["a1"].fields["temp_c"].value == 31.5
    assert out.derived["vibration"].value == pytest.approx(0.03)
    # calibrated values absent -> absent (not 0); NaN is dropped as unavailable
    assert "ph" not in out.nodes["a2"].fields
    assert "turbidity_mv" not in out.nodes["a2"].fields
    assert out.nodes["a2"].fields["ph_valid"].value is True
    assert out.derived["conductivity"].value is None
    assert out.derived["conductivity"].note


def test_vibration_unavailable_when_axes_come_from_different_messages() -> None:
    rows = [
        {"_measurement": "mech", "_field": "accel_x_std", "_value": 0.01, "_time": recent(10)},
        {"_measurement": "mech", "_field": "accel_y_std", "_value": 0.02, "_time": recent(10)},
        {"_measurement": "mech", "_field": "accel_z_std", "_value": 0.02, "_time": recent(400)},
    ]
    svc, _ = service(lambda q, p: rows)
    assert svc.latest("demo").derived["vibration"].value is None


def test_status_states_and_message_rate() -> None:
    def responder(q: str, p: dict) -> list[dict]:
        if "last()" in q:
            return [
                {"_measurement": "mech", "_field": "temp_c", "_value": 30.0, "_time": recent(20)},
                {"_measurement": "water", "_field": "samples", "_value": 10.0, "_time": recent(300)},
            ]
        # message timestamps over the last 10 minutes
        n = 20 if p.get("measurement") == "mech" else 9
        return [{"_time": recent(i * 30)} for i in range(n)]

    svc, _ = service(responder)
    out = svc.status("demo")
    assert out.nodes["a1"].state == "online"
    assert out.nodes["a2"].state == "stale"
    assert out.nodes["a1"].messages_10m == 20 and out.nodes["a1"].expected_10m == 20
    assert out.nodes["a2"].messages_10m == 9
    assert out.overall == "degraded"


def test_series_keeps_gaps_and_scales_conductivity() -> None:
    rows = [
        {"_field": "tds_ppm", "_time": T0, "_value": 65.0},
        # 10:01 missing entirely: nothing is invented for it
        {"_field": "tds_ppm", "_time": T0 + timedelta(minutes=2), "_value": 130.0},
        {"_field": "ph", "_time": T0, "_value": 7.1},
    ]
    svc, client = service(lambda q, p: rows)
    rng = TimeRange(T0 - timedelta(hours=1), T0 + timedelta(minutes=5))
    out = svc.series("water", "demo", ["ph", "conductivity", "flow_lpm"], rng, None)
    assert [p.v for p in out.series["conductivity"]] == pytest.approx([100.0, 200.0])
    assert len(out.series["conductivity"]) == 2  # the gap stays a gap
    assert out.series["flow_lpm"] == []  # absent field -> no points, not zeros
    assert out.window == "30s"
    _, params = client.api.calls[0]
    assert "tds_ppm" in params.values()  # fetched to derive conductivity


def test_summarise_messages_finds_gaps() -> None:
    rng = TimeRange(T0, T0 + timedelta(minutes=30))
    times = [T0 + timedelta(seconds=s) for s in range(0, 600, 30)]  # first 10 min
    times += [T0 + timedelta(seconds=s) for s in range(900, 1500, 30)]  # 5 min hole, then 10 min
    q = summarise_messages("a1", "mech", times, rng, 60)
    assert q.expected == 60 and q.received == 40
    assert q.completeness_pct == pytest.approx(66.7)
    kinds = {g.kind for g in q.gaps}
    assert kinds == {"between", "since_last"}
    assert q.longest_gap is not None and q.longest_gap.duration_s == 330
    assert sum(b.count for b in q.rate) == 40


def test_summarise_messages_with_no_data() -> None:
    rng = TimeRange(T0, T0 + timedelta(hours=1))
    q = summarise_messages("a2", "water", [], rng, 60)
    assert q.received == 0 and q.completeness_pct == 0
    assert q.longest_gap is not None and q.longest_gap.kind == "no_data"


def test_unreachable_influx_maps_to_unavailable() -> None:
    reader = InfluxReader(RaisingClient(NewConnectionError(None, "refused")), "cadenceguard")  # type: ignore[arg-type]
    svc = MonitoringService(reader, "pumps", "fused_features")
    with pytest.raises(InfluxUnavailable):
        svc.pumps()


def test_bad_token_maps_to_unauthorized() -> None:
    reader = InfluxReader(RaisingClient(ApiException(status=401, reason="Unauthorized")), "cadenceguard")
    with pytest.raises(InfluxUnauthorized):
        MonitoringService(reader, "pumps", "fused_features").pumps()


def test_unreadable_fused_bucket() -> None:
    exc = ApiException(status=404, reason="Not Found")
    reader = InfluxReader(RaisingClient(exc), "cadenceguard")
    with pytest.raises(BucketNotReadable):
        MonitoringService(reader, "pumps", "fused_features").fused_latest("demo")


def test_health_reports_bucket_access() -> None:
    svc, _ = service(lambda q, p: [{"name": "pumps"}])
    h = svc.health()
    assert h.influx_reachable and h.influx_authorized
    assert h.pumps_bucket_readable and not h.fused_bucket_readable

    svc, _ = service(lambda q, p: [], reachable=False)
    assert svc.health().influx_reachable is False


def test_pumps_lists_distinct_ids_with_simulated_flag() -> None:
    rows = [
        {"pump_id": "demo", "site": "badulla", "node": "a1", "_time": recent(5)},
        {"pump_id": "demo", "site": "badulla", "node": "a2", "_time": recent(8)},
        {"pump_id": "pump1", "site": "badulla", "node": "a1", "_time": recent(50)},
    ]
    svc, _ = service(lambda q, p: rows)
    pumps = svc.pumps().pumps
    assert [p.pump_id for p in pumps] == ["pump1", "demo"]  # real pumps first
    assert pumps[1].is_simulated and pumps[1].nodes == ["a1", "a2"]
