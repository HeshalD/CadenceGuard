import time

import pandas as pd
import pytest

import fetch_recent_weather as fw

PAYLOAD = {"daily": {"time": ["2026-01-01", "2026-01-02"], "precipitation_sum": [1.5, None],
                     "temperature_2m_max": [28.0, 29.0], "temperature_2m_min": [20.0, 21.0],
                     "relative_humidity_2m_mean": [80, 82]}}


class FakeSession:
    def __init__(self, payload=PAYLOAD, error=None):
        self.payload, self.error, self.calls = payload, error, []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params, timeout))
        if self.error:
            raise self.error
        outer = self

        class R:
            def raise_for_status(self):
                pass

            def json(self):
                return outer.payload
        return R()


def test_parse_has_same_columns_as_existing_weather_data():
    df = fw.parse_response(PAYLOAD)
    assert list(df.columns) == ["date", "rainfall_mm", "temperature_max_c", "temperature_min_c", "humidity_mean_pct"]
    assert pd.isna(df["rainfall_mm"].iloc[1]) and df["humidity_mean_pct"].iloc[0] == 80


def test_request_uses_documented_parameters():
    s = FakeSession()
    fw.fetch(past_days=7, session=s)
    url, params, timeout = s.calls[0]
    assert url == "https://api.open-meteo.com/v1/forecast" and timeout
    assert params["past_days"] == 7 and params["timezone"] == "Asia/Colombo"
    assert params["latitude"] == 6.9934 and params["longitude"] == 81.0550
    assert set(params["daily"].split(",")) == set(fw.DAILY_VARIABLES)


def test_refresh_writes_then_skips_while_fresh(tmp_path):
    path = tmp_path / "live" / "weather_recent.csv"
    s = FakeSession()
    assert fw.refresh(path, session=s)[0] and path.exists()
    assert not fw.refresh(path, session=s)[0] and len(s.calls) == 1
    assert fw.refresh(path, force=True, session=s)[0] and len(s.calls) == 2


def test_stale_after_six_hours(tmp_path):
    path = tmp_path / "w.csv"
    path.write_text("date\n")
    assert not fw.is_stale(path)
    assert fw.is_stale(path, now=time.time() + 6 * 3600 + 60)
    assert fw.is_stale(tmp_path / "missing.csv")


def test_merge_keeps_older_days_and_new_values_win(tmp_path):
    path = tmp_path / "w.csv"
    pd.DataFrame({"date": ["2025-12-31", "2026-01-01"], "rainfall_mm": [9.0, 9.0], "temperature_max_c": 1.0,
                  "temperature_min_c": 1.0, "humidity_mean_pct": 1.0}).to_csv(path, index=False)
    out = fw.merge_with_existing(fw.parse_response(PAYLOAD), path)
    assert len(out) == 3 and out.loc[out["date"] == "2026-01-01", "rainfall_mm"].iloc[0] == 1.5
    assert out["date"].is_monotonic_increasing


def test_network_failure_keeps_old_file_and_does_not_raise(tmp_path):
    path = tmp_path / "w.csv"
    path.write_text("keep me")
    ok, msg = fw.refresh(path, force=True, session=FakeSession(error=ConnectionError("down")))
    assert not ok and "keeping existing file" in msg and path.read_text() == "keep me"


def test_loads_into_live_pipeline(tmp_path):
    import live_pipeline as lp
    path = tmp_path / "w.csv"
    fw.refresh(path, session=FakeSession())
    w = lp.load_weather(path)
    assert w.loc[pd.Timestamp("2026-01-01"), "rainfall_mm"] == 1.5
    assert lp.load_weather(tmp_path / "none.csv").empty
