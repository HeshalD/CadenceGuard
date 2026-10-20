import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import influx_v2_writer as iw
import live_pipeline as lp
import settings_live as cfg

T0 = pd.Timestamp("2026-01-02T10:00:00Z")


class FakeWriteApi:
    def __init__(self, fail_times=0):
        self.fail_times, self.calls = fail_times, []

    def write(self, bucket=None, org=None, record=None):
        self.calls.append((bucket, len(record)))
        if len(self.calls) <= self.fail_times:
            raise ConnectionError("boom SECRET-W")

    def close(self):
        pass


class FakeClient:
    def __init__(self, api=None):
        self.api = api or FakeWriteApi()

    def write_api(self, write_options=None):
        return self.api

    def close(self):
        pass


def frame(n=2, **over):
    idx = pd.date_range(T0, periods=n, freq="5min")
    base = {c: 1.5 for c in iw.load_schema()["fields"]}
    df = pd.DataFrame({c: pd.Series(1.5, index=idx, dtype="float64") for c in base}, index=idx)
    for flag in lp.FLAG_COLUMNS:
        df[flag] = True
    for k, v in over.items():
        df[k] = v
    return df


def line(point):
    return point.to_line_protocol()


# ------------------------------------------------------------------ bucket guard
def test_writer_refuses_the_raw_bucket():
    w = iw.Writer(FakeClient())
    with pytest.raises(iw.ForbiddenBucket, match="raw bucket"):
        w._write_batch([object()], "pumps")


def test_writer_refuses_any_bucket_other_than_the_output_bucket():
    w = iw.Writer(FakeClient())
    with pytest.raises(iw.ForbiddenBucket, match="only INFLUX_OUT_BUCKET"):
        w._write_batch([object()], "something_else")
    iw.assert_target_bucket("fused_features")              # the default output bucket is fine


def test_misconfigured_out_bucket_equal_to_raw_is_refused(monkeypatch):
    monkeypatch.setenv("INFLUX_OUT_BUCKET", "pumps")
    with pytest.raises(iw.ForbiddenBucket):
        iw.assert_target_bucket("pumps")
    monkeypatch.setenv("INFLUX_BUCKET", "rawx")
    monkeypatch.setenv("INFLUX_OUT_BUCKET", "rawx")
    with pytest.raises(iw.ForbiddenBucket):
        iw.Writer(FakeClient()).write_points([object()])


def test_bucket_asserted_before_every_batch(monkeypatch):
    seen = []
    real = iw.assert_target_bucket
    monkeypatch.setattr(iw, "assert_target_bucket", lambda b: (seen.append(b), real(b)))
    api = FakeWriteApi()
    iw.Writer(FakeClient(api)).write_points([object()] * 12001)
    assert len(api.calls) == 3 and len(seen) == 3
    assert {b for b, _ in api.calls} == {"fused_features"}


def test_writer_source_never_names_the_read_token():
    src = Path(iw.__file__).read_text()
    assert "INFLUX_TOKEN" not in src and "TOKEN_READ" not in src.replace("TOKEN_READ_OUT", "")


def test_missing_write_token_exits_with_message():
    with pytest.raises(SystemExit) as exc:
        iw.get_write_client()
    assert "INFLUX_WRITE_TOKEN" in str(exc.value)


# ------------------------------------------------------------------ batching + retries
def test_batching_splits_at_5000():
    sizes = [len(b) for b in iw.batches(list(range(12001)))]
    assert sizes == [5000, 5000, 2001] and iw.MAX_BATCH == 5000
    assert [len(b) for b in iw.batches(list(range(5000)))] == [5000]
    assert list(iw.batches([])) == []


def test_retries_with_exponential_backoff_then_success():
    sleeps, api = [], FakeWriteApi(fail_times=3)
    w = iw.Writer(FakeClient(api), sleep=sleeps.append)
    assert w.write_points([object()] * 3) == 3
    assert sleeps == [1.0, 2.0, 4.0] and len(api.calls) == 4


def test_gives_up_after_retries_and_never_leaks_the_token(monkeypatch):
    monkeypatch.setenv("INFLUX_WRITE_TOKEN", "SECRET-W")
    sleeps, api = [], FakeWriteApi(fail_times=99)
    w = iw.Writer(FakeClient(api), sleep=sleeps.append)
    with pytest.raises(iw.WriteFailed) as exc:
        w.write_points([object()])
    assert len(api.calls) == iw.RETRIES and sleeps == [1.0, 2.0, 4.0, 8.0]
    assert "SECRET-W" not in str(exc.value)


# ------------------------------------------------------------------ points
def test_exactly_four_tags_utc_second_timestamp():
    pts = iw.build_points(frame(1), "badulla", "p1")
    text = line(pts[0])
    head = text.split(" ")[0]
    assert head == "fused_features,data_source=live,fv=v1,pump_id=p1,site=badulla"
    assert text.endswith(str(int(T0.timestamp())))          # second precision epoch


def test_nan_and_inf_omitted_floats_stay_floats_bools_stay_bools():
    df = frame(1)
    df["pH"], df["tds"], df["vibration"] = np.nan, np.inf, -np.inf
    df["n_msgs_mech"] = 10.0
    df["wai_available"], df["psi_available"] = False, True
    text = line(iw.build_points(df, "badulla", "p1")[0])
    fields = text.split(" ")[1]
    for omitted in ("pH=", "tds=", "vibration="):
        assert not re.search(rf"(^|,){omitted}", fields)
    assert "n_msgs_mech=10," in fields + "," or "n_msgs_mech=10" in fields     # float, no 'i' suffix
    assert not re.search(r"=-?\d+i", fields)                                    # never int
    assert "wai_available=false" in fields and "psi_available=true" in fields
    assert '"' not in fields                                                    # no string fields


def test_all_fields_omitted_row_is_skipped():
    df = frame(2)
    for col in df.columns:
        df[col] = np.nan if col not in lp.FLAG_COLUMNS else df[col]
    pts = iw.build_points(df.drop(columns=lp.FLAG_COLUMNS), "badulla", "p1")
    assert pts == []


def test_rows_with_only_flags_counters_and_weather_are_not_written():
    df = frame(3)
    nan_cols = [c for c in df.columns if c not in lp.FLAG_COLUMNS
                and c not in iw.NON_DATA_FIELDS]
    df.loc[df.index[[0, 2]], nan_cols] = np.nan                  # rows 0 and 2: no numeric data at all
    df["n_msgs_mech"] = 0.0
    stats = {}
    pts = iw.build_points(df, "badulla", "p1", stats=stats)
    assert len(pts) == 1 and stats["no_data_rows"] == 2
    assert int(pts[0].to_line_protocol().split(" ")[2]) == int(df.index[1].timestamp())
    assert list(iw.no_data_mask(df)) == [True, False, True]


def test_weather_and_its_lag_do_not_count_as_data():
    # a bin where both devices were silent still has weather and rainfall_mm_lag_1d from the day before
    df = frame(2)
    device_cols = [c for c in df.columns if c not in lp.FLAG_COLUMNS and c not in iw.NON_DATA_FIELDS]
    df[device_cols] = np.nan
    df["rainfall_mm"], df["rainfall_mm_lag_1d"] = 2.0, 5.0
    assert list(iw.no_data_mask(df)) == [True, True]
    assert iw.build_points(df, "badulla", "p1") == []


def test_row_with_a_single_finite_feature_is_written():
    df = frame(1)
    cols = [c for c in df.columns if c not in lp.FLAG_COLUMNS and c != "temperature"]
    df[cols] = np.nan
    assert len(iw.build_points(df, "badulla", "p1")) == 1


def test_integer_valued_floats_stay_float_type():
    df = frame(1, flow_pulses=100.0)
    fields = line(iw.build_points(df, "badulla", "p1")[0]).split(" ")[1]
    assert re.search(r"flow_pulses=100(\.0)?(,|$)", fields) and "flow_pulses=100i" not in fields


def test_timestamps_converted_to_utc():
    df = frame(1)
    df.index = df.index.tz_convert("Asia/Colombo")
    assert line(iw.build_points(df, "badulla", "p1")[0]).endswith(str(int(T0.timestamp())))
    naive = frame(1)
    naive.index = naive.index.tz_localize(None)
    with pytest.raises(iw.SchemaMismatch, match="tz-aware"):
        iw.build_points(naive, "badulla", "p1")


def test_same_window_gives_identical_points():
    a = [line(p) for p in iw.build_points(frame(3), "badulla", "p1")]
    b = [line(p) for p in iw.build_points(frame(3).copy(), "badulla", "p1")]
    assert a == b and len(set(a)) == 3


def test_fv_follows_feature_version(monkeypatch):
    monkeypatch.setattr(cfg, "FEATURE_VERSION", "v2")
    assert ",fv=v2," in line(iw.build_points(frame(1), "badulla", "p1")[0])


# ------------------------------------------------------------------ schema
def test_schema_file_matches_pipeline_output():
    schema = iw.load_schema()
    out = lp.process_window(None, None, None, T0, T0 + lp.BIN, None)
    assert list(schema["fields"]) == list(out.columns)
    assert {c for c, t in schema["fields"].items() if t == "bool"} == set(lp.FLAG_COLUMNS)
    assert schema["tags"] == ["site", "pump_id", "data_source", "fv"]
    iw.verify_columns(out)


def test_type_mismatch_refuses_to_write():
    api = FakeWriteApi()
    w = iw.Writer(FakeClient(api))
    for bad in ({"wai_available": 1.0},                    # float where bool expected
                {"pH": True},                              # bool where float expected
                {"temperature": 3},                        # int where float expected
                {"vibration": "x"}):                       # string
        with pytest.raises(iw.SchemaMismatch):
            w.write_dataframe(frame(1, **bad), "badulla", "p1")
    assert api.calls == []


def test_unknown_passthrough_columns_must_be_float():
    iw.verify_columns(frame(1, accel_x_std=0.1, cal_rev=1.0))
    with pytest.raises(iw.SchemaMismatch):
        iw.verify_columns(frame(1, some_new_flag=True))


def test_tag_columns_are_not_allowed_in_the_dataframe():
    with pytest.raises(iw.SchemaMismatch, match="tags"):
        iw.verify_columns(frame(1, pump_id="p1"))
