import re
from pathlib import Path

import pandas as pd
import pytest

import influx_v2_io as io
import settings_live as cfg


class FakeQueryApi:
    def __init__(self, result=None, error=None):
        self.result, self.error, self.queries = result, error, []

    def query_data_frame(self, query, org=None):
        self.queries.append(query)
        if self.error:
            raise self.error
        return self.result


class FakeClient:
    def __init__(self, **kw):
        self.api = FakeQueryApi(**kw)

    def query_api(self):
        return self.api

    def ping(self):
        return True


def _flux_frame(times, **fields):
    df = pd.DataFrame({"result": "_result", "table": 0, "_time": pd.to_datetime(times, utc=True),
                       "site": "badulla", "pump_id": "test", "node": "a1", **fields})
    return df


T0, T1 = "2026-01-01T10:00:00Z", "2026-01-01T11:00:00Z"


def test_reader_has_no_write_code():
    src = (Path(io.__file__)).read_text()
    code = re.sub(r'""".*?"""', "", src, flags=re.S)       # ignore the docstring
    for forbidden in ("write_api", ".write(", "WritePrecision", "delete_api", "Point(", "INFLUX_WRITE_TOKEN",
                      "INFLUX_OUT_BUCKET", "get_out_bucket"):
        assert forbidden not in code, forbidden


def test_reader_only_queries_raw_bucket():
    q = io.build_query("mech", T0, T1, "test", "badulla")
    assert 'from(bucket: "pumps")' in q
    assert "fused_features" not in q
    assert 'r._measurement == "mech"' in q and "pivot(" in q
    assert "group(" not in q           # group() + pivot fails on mixed bool/float fields (real A2 data)


def test_bucket_follows_env_but_not_caller(monkeypatch):
    monkeypatch.setenv("INFLUX_BUCKET", "pumps2")
    assert 'from(bucket: "pumps2")' in io.build_query("mech", T0, T1, "test", "badulla")
    with pytest.raises(TypeError):
        io.read_measurement("mech", T0, T1, bucket="other", client=FakeClient(result=[]))


def test_unsafe_values_rejected():
    with pytest.raises(ValueError):
        io.build_query("mech", T0, T1, 'x") or true //', "badulla")


def test_list_of_frames_is_concatenated_into_one_tidy_frame():
    f1 = _flux_frame(["2026-01-01T10:00:30Z", "2026-01-01T10:01:00Z"], temp_c=[40.0, 41.0])
    f2 = _flux_frame(["2026-01-01T10:01:30Z"], temp_c=[42.0], current_rms_raw=[5.0])
    out = io.read_measurement("mech", T0, T1, "test", "badulla", client=FakeClient(result=[f1, f2]))
    assert isinstance(out, pd.DataFrame)
    assert str(out.index.tz) == "UTC" and out.index.is_monotonic_increasing
    assert list(out.columns) == ["temp_c", "current_rms_raw"]     # no meta / tag columns
    assert len(out) == 3


def test_empty_results_give_empty_frame_not_error():
    for result in ([], None, pd.DataFrame(), [pd.DataFrame()]):
        out = io.read_measurement("water", T0, T1, "test", "badulla", client=FakeClient(result=result))
        assert out.empty and str(out.index.tz) == "UTC"


def test_connection_error_gives_tunnel_message():
    err = ConnectionError("Max retries exceeded: connection refused")
    with pytest.raises(io.InfluxUnavailable, match="SSH tunnel"):
        io.read_measurement("mech", T0, T1, "test", "badulla", client=FakeClient(error=err))


def test_other_errors_are_readable_and_never_leak_the_token(monkeypatch):
    monkeypatch.setenv("INFLUX_TOKEN", "SECRET-TOKEN-VALUE")
    err = RuntimeError("401 unauthorized for SECRET-TOKEN-VALUE")
    with pytest.raises(io.InfluxReadError) as exc:
        io.read_measurement("mech", T0, T1, "test", "badulla", client=FakeClient(error=err))
    assert "SECRET-TOKEN-VALUE" not in str(exc.value) and "mech" in str(exc.value)


def test_health_check_unreachable_message(monkeypatch):
    class Down:
        def ping(self):
            raise OSError("connection refused")
    ok, msg = io.health_check(Down())
    assert not ok and "SSH tunnel" in msg


def test_field_keys_discovered_from_schema():
    frame = pd.DataFrame({"_value": ["temp_c", "accel_x_std", "temp_c"]})
    keys = io.field_keys("mech", T0, T1, client=FakeClient(result=frame))
    assert keys == ["accel_x_std", "temp_c"]


def test_missing_read_token_exits_with_message(monkeypatch, capsys):
    with pytest.raises(SystemExit) as exc:
        io.get_client()
    assert "INFLUX_TOKEN" in str(exc.value)


def test_data_source_default_and_override(monkeypatch):
    assert cfg.resolve_source() == "replay_v3"
    monkeypatch.setenv("DATA_SOURCE", "live_v2")
    assert cfg.resolve_source() == "live_v2"
    assert cfg.resolve_source("replay_v3") == "replay_v3"
    with pytest.raises(ValueError):
        cfg.resolve_source("nope")


def test_pump_and_site_defaults(monkeypatch):
    assert cfg.get_pump_id() == "test" and cfg.get_site() == "badulla"
    assert cfg.is_placeholder_pump()
    monkeypatch.setenv("PUMP_ID", "p7")
    assert not cfg.is_placeholder_pump()
