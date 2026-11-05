import json

import numpy as np
import pandas as pd
import pytest

import influx_v2_writer as iw
import live_pipeline as lp
import run_pipeline_live as rl
import settings_live as cfg

T0 = pd.Timestamp("2026-01-02T10:00:00Z")
NOW = T0 + pd.Timedelta(minutes=40)          # data ends at T0+30 min; grace finalizes up to T0+35


def raw(n=60, calibrated=True):
    idx = pd.date_range(T0 + pd.Timedelta(seconds=30), periods=n, freq="30s", tz="UTC")
    mech = pd.DataFrame({"temp_c": 40.0, "accel_x_std": 0.03, "accel_y_std": 0.04, "accel_z_std": 0.0,
                         "current_rms_raw": 1000.0}, index=idx)
    water = pd.DataFrame({"ph_valid": True, "ph_calibrated": calibrated, "turbidity_valid": True,
                          "turbidity_calibrated": calibrated, "tds_valid": True, "tds_calibrated": calibrated,
                          "flow_pulses": 10.0}, index=idx)
    if calibrated:
        water["ph"], water["turbidity_ntu"], water["tds_ppm"] = 8.0, 3.0, 150.0
    return mech, water


class Reader:
    def __init__(self, mech, water, fail=False):
        self.data = {"mech": mech, "water": water}
        self.calls, self.fail = [], fail

    def __call__(self, measurement, start, stop):
        self.calls.append((measurement, start, stop))
        if self.fail:
            raise ConnectionError("tunnel closed")
        df = self.data[measurement]
        return df[(df.index >= start) & (df.index < stop)]


class FakeWriter:
    def __init__(self, fail_first=0, csv_path=None):
        self.fail_first, self.calls, self.csv_path, self.csv_existed = fail_first, [], csv_path, []

    def write_dataframe(self, df, site, pump_id):
        self.csv_existed.append(self.csv_path.exists())
        self.calls.append((len(df), site, pump_id, df.copy()))
        if len(self.calls) <= self.fail_first:
            raise iw.WriteFailed("InfluxDB down")
        return len(df)


def make_runner(tmp_path, reader=None, writer=None, write_influx=True, start=T0, now=NOW, baseline=None, **kw):
    reader = reader or Reader(*raw())
    csv = tmp_path / "fused_features.csv"
    writer = writer if writer is not None else FakeWriter(csv_path=csv)
    runner = rl.LiveRunner(read_fn=reader, writer=writer, now_fn=lambda: now, next_start=start,
                           write_influx=write_influx, weather_fn=lambda: pd.DataFrame(),
                           pump_id=kw.pop("pump_id", "p1"), site="badulla", baseline_fn=lambda: baseline,
                           state_file=tmp_path / "state.json", csv_file=csv, cache_dir=tmp_path / "cache", **kw)
    return runner, reader, writer


# ------------------------------------------------------------------ dry run
def test_dry_run_writes_csv_but_nothing_else(tmp_path):
    runner, _, writer = make_runner(tmp_path, write_influx=False, writer=None)
    status, feats = runner.cycle()
    assert status == "processed" and len(feats) == 7                      # bins 10:00 .. 10:30
    csv = pd.read_csv(tmp_path / "fused_features.csv")
    assert len(csv) == 7 and set(csv["data_source"]) == {"live"} and set(csv["fv"]) == {"v1"}
    assert csv["timestamp"].iloc[0] == "2026-01-02T10:00:00Z"
    assert not (tmp_path / "state.json").exists()                         # cursor in memory only
    assert runner.next_start == T0 + pd.Timedelta(minutes=35)


# ------------------------------------------------------------------ cursor rules
def test_successful_write_advances_cursor_and_csv_comes_first(tmp_path):
    runner, _, writer = make_runner(tmp_path)
    status, _ = runner.cycle()
    assert status == "processed" and writer.csv_existed == [True]         # CSV already on disk at write time
    state = json.loads((tmp_path / "state.json").read_text())
    assert state["next_start"] == "2026-01-02T10:35:00Z" and state["pump_id"] == "p1" and state["fv"] == "v1"
    assert runner.next_start == T0 + pd.Timedelta(minutes=35)


def test_failed_write_keeps_cursor_then_retry_succeeds_without_duplicate_csv_rows(tmp_path):
    csv = tmp_path / "fused_features.csv"
    writer = FakeWriter(fail_first=1, csv_path=csv)
    runner, _, _ = make_runner(tmp_path, writer=writer)
    status, _ = runner.cycle()
    assert status == "write_failed"
    assert runner.next_start == T0 and not (tmp_path / "state.json").exists()
    assert len(pd.read_csv(csv)) == 7                                     # CSV was written first

    status, _ = runner.cycle()                                            # next cycle retries the same window
    assert status == "processed" and runner.next_start == T0 + pd.Timedelta(minutes=35)
    assert len(pd.read_csv(csv)) == 7 and (tmp_path / "state.json").exists()   # no duplicate rows
    assert writer.calls[0][0] == writer.calls[1][0] == 7


def test_failed_write_never_crashes_and_never_logs_a_token(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("INFLUX_WRITE_TOKEN", "SECRET-W")

    class Boom(FakeWriter):
        def write_dataframe(self, *a, **k):
            raise RuntimeError("401 SECRET-W")
    runner, _, _ = make_runner(tmp_path, writer=Boom())
    assert runner.cycle()[0] == "write_failed"
    out = capsys.readouterr().out
    assert "ERROR writing" in out and "SECRET-W" not in out


def test_read_failure_is_survived(tmp_path):
    runner, _, _ = make_runner(tmp_path, reader=Reader(*raw(), fail=True))
    assert runner.cycle()[0] == "read_failed" and runner.next_start == T0


def test_idle_when_no_bin_is_complete_yet(tmp_path):
    runner, _, writer = make_runner(tmp_path, now=T0 + pd.Timedelta(minutes=1))
    assert runner.cycle()[0] == "idle" and writer.calls == []


def test_second_cycle_reads_incrementally_not_25_hours(tmp_path):
    runner, reader, _ = make_runner(tmp_path)
    runner.cycle()
    first = len(reader.calls)
    runner.now_fn = lambda: NOW + pd.Timedelta(minutes=1)
    runner.cycle()
    later = reader.calls[first:]
    assert later and all(b - a < pd.Timedelta(minutes=30) for _, a, b in later)
    assert all((b - a) >= pd.Timedelta(0) for _, a, b in reader.calls)
    seed = reader.calls[0]
    assert seed[2] - seed[1] >= pd.Timedelta(hours=25)                    # the one seed read


def test_max_hours_limits_a_cycle(tmp_path):
    runner, _, _ = make_runner(tmp_path, max_hours=0.25)
    _, feats = runner.cycle()
    assert len(feats) == 3 and runner.next_start == T0 + pd.Timedelta(minutes=15)


def test_late_message_before_an_unmoved_cursor_is_still_picked_up(tmp_path):
    mech, water = raw()
    late = T0 + pd.Timedelta(seconds=30)
    now = T0 + pd.Timedelta(minutes=6, seconds=10)
    # A1 streams to 10:06:30; A2 stalled at 10:02:00 -> nothing complete yet, cursor stays at 10:00
    reader = Reader(mech[mech.index <= T0 + pd.Timedelta(minutes=6, seconds=30)].drop(index=late),
                    water[water.index <= T0 + pd.Timedelta(minutes=2)])
    runner, _, _ = make_runner(tmp_path, reader=reader, now=now)
    assert runner.cycle()[0] == "idle" and late not in runner.mech.df.index
    reader.data["mech"] = mech[mech.index <= T0 + pd.Timedelta(minutes=6, seconds=30)]   # the old message arrives
    assert runner.cycle()[0] == "idle" and late in runner.mech.df.index


# ------------------------------------------------------------------ rows with no data
def test_rows_without_numeric_data_stay_in_csv_but_are_not_written(tmp_path, capsys):
    class Api:
        calls = []

        def write(self, bucket=None, org=None, record=None):
            self.calls.append(len(record))

    class Client:
        api = Api()

        def write_api(self, write_options=None):
            return self.api

        def close(self):
            pass

    empty = pd.DataFrame(index=pd.DatetimeIndex([], tz="UTC"))
    runner, _, _ = make_runner(tmp_path, reader=Reader(empty, empty), writer=iw.Writer(Client()),
                               now=T0 + pd.Timedelta(minutes=30))
    status, feats = runner.cycle()
    assert status == "processed" and len(feats) == 5                       # grace finalized 10:00 .. 10:20
    assert len(pd.read_csv(tmp_path / "fused_features.csv")) == 5          # all kept locally
    assert Client.api.calls == []                                          # nothing written to InfluxDB
    assert runner.no_data_rows == 5 and "no-data rows (CSV only): 5" in capsys.readouterr().out
    assert (tmp_path / "state.json").exists()                              # cursor still advances


# ------------------------------------------------------------------ idempotency, CSV rules
def test_rerunning_the_same_window_gives_identical_points(tmp_path):
    lines = []
    for sub in ("a", "b"):
        (tmp_path / sub).mkdir()
        runner, _, writer = make_runner(tmp_path / sub, baseline=None)
        runner.cycle()
        lines.append([p.to_line_protocol() for p in iw.build_points(writer.calls[0][3], "badulla", "p1")])
    assert lines[0] == lines[1] and len(lines[0]) == 7


def test_csv_first_wins_and_warns_when_values_differ(tmp_path, capsys):
    csv = tmp_path / "f.csv"
    feats = lp.process_window(*raw(), None, T0, T0 + lp.BIN, None, "p1")
    assert rl.append_csv(feats, "badulla", "p1", csv) == 1
    changed = feats.copy()
    changed["temperature"] = 99.0
    assert rl.append_csv(changed, "badulla", "p1", csv) == 0
    out = capsys.readouterr().out
    assert "WARNING" in out and "temperature" in out
    assert pd.read_csv(csv)["temperature"].iloc[0] == 40.0                # old value kept
    assert rl.append_csv(feats, "badulla", "p1", csv) == 0
    assert "WARNING" not in capsys.readouterr().out                       # identical re-run: silent


def test_csv_adds_new_passthrough_columns_without_losing_rows(tmp_path):
    csv = tmp_path / "f.csv"
    a = lp.process_window(*raw(), None, T0, T0 + lp.BIN, None, "p1")
    rl.append_csv(a, "badulla", "p1", csv)
    b = lp.process_window(*raw(), None, T0 + lp.BIN, T0 + 2 * lp.BIN, None, "p1")
    b["brand_new_field"] = 1.0
    rl.append_csv(b, "badulla", "p1", csv)
    out = pd.read_csv(csv)
    assert len(out) == 2 and "brand_new_field" in out.columns and pd.isna(out["brand_new_field"].iloc[0])


# ------------------------------------------------------------------ state file
def test_state_ignored_for_another_pump_or_fv(tmp_path):
    p = tmp_path / "s.json"
    rl.save_state(p, T0, "p1", "badulla")
    assert rl.read_state(p, "p1", "badulla") == T0
    assert rl.read_state(p, "p2", "badulla") is None
    assert rl.read_state(tmp_path / "nope.json", "p1", "badulla") is None


def test_live_state_and_outputs_are_separate_from_replay_files():
    for path in (cfg.STATE_FILE_LIVE, cfg.BASELINE_FILE_REAL, cfg.OUTPUT_CSV_LIVE, cfg.WEATHER_CSV, cfg.CACHE_DIR):
        assert path.parent.name == "live" or path.parent.parent.name == "live"
    assert cfg.STATE_FILE_LIVE.name != "pipeline_state.json" and cfg.BASELINE_FILE_REAL.name != "baseline_stats.json"


# ------------------------------------------------------------------ startup rules
def test_write_flag_without_write_token_exits_before_anything(monkeypatch):
    monkeypatch.setenv("INFLUX_TOKEN", "r")
    import influx_v2_io as io
    monkeypatch.setattr(io, "get_client", lambda: pytest.fail("must not touch InfluxDB"))
    with pytest.raises(SystemExit) as exc:
        rl.main(["--write-influx", "--once"])
    assert "INFLUX_WRITE_TOKEN" in str(exc.value)


def test_missing_read_token_exits():
    with pytest.raises(SystemExit) as exc:
        rl.main(["--once"])
    assert "INFLUX_TOKEN" in str(exc.value)


def test_tunnel_down_prints_message_and_stops(monkeypatch):
    monkeypatch.setenv("INFLUX_TOKEN", "r")
    import influx_v2_io as io
    monkeypatch.setattr(io, "get_client", lambda: object())
    monkeypatch.setattr(io, "health_check", lambda c: (False, cfg.TUNNEL_MESSAGE))
    with pytest.raises(SystemExit, match="SSH tunnel"):
        rl.main(["--once"])


def test_default_source_is_replay_and_live_runner_rejects_it():
    assert cfg.resolve_source() == "replay_v3"
    with pytest.raises(SystemExit):
        rl.main(["--source", "replay_v3"])
