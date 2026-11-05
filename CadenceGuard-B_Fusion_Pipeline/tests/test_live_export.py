import pandas as pd
import pytest

import export_training_set as ex


def rows():
    idx = pd.date_range("2026-01-02T10:00:00Z", periods=8, freq="5min", name="timestamp")
    return pd.DataFrame({
        #                          ph    ph    ok    ok    cal   cal   base  base
        "placeholder_pump_id": [True, True, False, False, False, False, False, False],
        "calibrated_inputs":   [True, True, True, False, True, True, True, True],
        "baseline_available":  [True, True, True, True, False, True, True, True],
        "water_aggression_index": range(8)}, index=idx)


def test_filters_keep_only_training_rows_and_count_each_removal():
    kept, removed = ex.apply_filters(rows())
    assert removed == {"placeholder_pump_id": 2, "calibrated_inputs": 1, "baseline_available": 1}
    assert len(kept) == 4
    assert (~kept["placeholder_pump_id"]).all() and kept["calibrated_inputs"].all() and kept["baseline_available"].all()


def test_filters_sequential_counts_add_up():
    df = rows()
    kept, removed = ex.apply_filters(df)
    assert len(df) - sum(removed.values()) == len(kept)


def test_filters_handle_object_and_string_booleans_and_missing_values():
    df = rows().astype(object)
    df.iloc[3, 0] = "True"                      # string from a CSV round trip -> removed by placeholder filter
    df.iloc[7, 1] = float("nan")                # missing flag fails the filter
    kept, removed = ex.apply_filters(df)
    # rows 0,1 placeholder + row 3 ("True" string) -> 3; row 7 (NaN flag) -> 1; row 4 (no baseline) -> 1
    assert removed == {"placeholder_pump_id": 3, "calibrated_inputs": 1, "baseline_available": 1}
    assert len(kept) == 3


def test_missing_flag_column_drops_everything_rather_than_training_on_unknowns():
    kept, removed = ex.apply_filters(rows().drop(columns=["calibrated_inputs"]))
    assert kept.empty and removed["calibrated_inputs"] == 6


def test_empty_input():
    kept, removed = ex.apply_filters(ex.tidy([]))
    assert kept.empty and set(removed.values()) == {0}


def test_query_targets_output_bucket_only():
    q = ex.build_query("fused_features", "2026-01-01", "2026-01-02", "P1", "v1")
    assert 'from(bucket: "fused_features")' in q and 'r.pump_id == "P1"' in q and 'r.fv == "v1"' in q
    with pytest.raises(ValueError):
        ex.build_query("pumps", "2026-01-01", "2026-01-02", "P1", "v1")
    with pytest.raises(ValueError):
        ex.build_query("fused_features", "2026-01-01", "2026-01-02", 'P1") or true', "v1")


def test_test_pump_is_refused(capsys):
    with pytest.raises(SystemExit, match="never be used for training"):
        ex.main(["--pump-id", "test", "--start", "2026-01-01", "--stop", "2026-01-02", "--out", "x.csv"])


def test_token_fallback_order(monkeypatch):
    with pytest.raises(SystemExit):
        ex.pick_token()
    monkeypatch.setenv("INFLUX_WRITE_TOKEN", "w")
    assert ex.pick_token() == "INFLUX_WRITE_TOKEN"
    monkeypatch.setenv("INFLUX_READ_OUT_TOKEN", "r")
    assert ex.pick_token() == "INFLUX_READ_OUT_TOKEN"


def test_end_to_end_with_fake_client(tmp_path, monkeypatch):
    frame = rows().reset_index()
    frame.insert(0, "_time", frame.pop("timestamp"))
    frame["pump_id"], frame["fv"], frame["result"], frame["table"] = "P1", "v1", "_result", 0

    class Api:
        def query_data_frame(self, q, org=None):
            assert "fused_features" in q
            return [frame]

    class Client:
        def query_api(self):
            return Api()

    df = ex.export(Client(), "P1", "v1", "2026-01-02", "2026-01-03")
    assert len(df) == 8 and "pump_id" not in df.columns and str(df.index.tz) == "UTC"
    kept, removed = ex.apply_filters(df)
    assert len(kept) == 4
