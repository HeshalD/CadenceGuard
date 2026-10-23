from datetime import datetime, timedelta, timezone

import pytest

from app.platform_services.monitoring import flux
from app.platform_services.monitoring.validation import (
    InvalidInput,
    TimeRange,
    parse_range,
    parse_window,
    validate_fields,
    validate_measurement,
    validate_pump_id,
)

NOW = datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc)
RNG = TimeRange(NOW - timedelta(hours=1), NOW)

INJECTIONS = [
    'demo") |> drop()',
    "demo or true",
    "demo\nbuckets()",
    "",
    "a" * 65,
    "pump id",
    "pump;id",
    'x"',
    "../etc",
    "pump.1",
]


@pytest.mark.parametrize("bad", INJECTIONS)
def test_bad_pump_ids_are_rejected(bad: str) -> None:
    with pytest.raises(InvalidInput):
        validate_pump_id(bad)
    with pytest.raises(InvalidInput):
        flux.latest_query("pumps", bad)
    with pytest.raises(InvalidInput):
        flux.series_query("pumps", "mech", bad, ["temp_c"], RNG, 30)


@pytest.mark.parametrize("good", ["demo", "test", "pump-01", "Badulla_P2"])
def test_good_pump_ids_pass(good: str) -> None:
    assert validate_pump_id(good) == good


@pytest.mark.parametrize("bad", ['temp_c") or true', "temp c", "a,b;c"])
def test_bad_field_names_are_rejected(bad: str) -> None:
    with pytest.raises(InvalidInput):
        validate_fields(bad)
    with pytest.raises(InvalidInput):
        flux.series_query("pumps", "mech", "demo", [bad], RNG, 30)


def test_fields_are_deduplicated_and_capped() -> None:
    assert validate_fields("a, b,a") == ["a", "b"]
    with pytest.raises(InvalidInput):
        validate_fields(",".join(f"f{i}" for i in range(9)))
    with pytest.raises(InvalidInput):
        validate_fields("")


@pytest.mark.parametrize("bad", ["mechx", "MECH", "water;", "", None])
def test_measurement_allow_list(bad: str | None) -> None:
    with pytest.raises(InvalidInput):
        validate_measurement(bad)


def test_series_query_binds_every_user_value_as_a_param() -> None:
    q = flux.series_query("pumps", "mech", "demo", ["temp_c", "accel_x_std"], RNG, 300)
    # user values never appear in the query text...
    for value in ("demo", "temp_c", "accel_x_std"):
        assert value not in q.text
    # ...they travel as bound params
    assert q.params["pump_id"] == "demo"
    assert q.params["f0"] == "temp_c" and q.params["f1"] == "accel_x_std"
    assert q.params["measurement"] == "mech"
    assert q.params["start"] == RNG.start and q.params["stop"] == RNG.stop
    assert q.params["every"] == timedelta(seconds=300)
    assert "r._field == params.f0 or r._field == params.f1" in q.text
    assert "createEmpty: false" in q.text  # gaps stay gaps
    assert "fill(" not in q.text  # never filled


def test_series_query_limits_field_count() -> None:
    with pytest.raises(ValueError):
        flux.series_query("pumps", "mech", "demo", [], RNG, 30)
    with pytest.raises(ValueError):
        flux.series_query("pumps", "mech", "demo", [f"f{i}" for i in range(9)], RNG, 30)


def test_fused_series_filters_to_numeric_and_bool() -> None:
    q = flux.series_query("fused_features", flux.FUSED_MEASUREMENT, "demo", ["pump_stress_index"], RNG, 60, numeric_only=True)
    assert 'import "types"' in q.text and "types.isType" in q.text


def test_other_builders_use_params() -> None:
    for q in (
        flux.pumps_query("pumps"),
        flux.latest_query("pumps", "demo"),
        flux.field_keys_query("pumps", "water", "demo"),
        flux.message_times_query("pumps", "mech", "demo", RNG),
        flux.vibration_series_query("pumps", "demo", RNG, 30),
        flux.flag_counts_query("pumps", "demo", RNG),
        flux.fused_latest_query("fused_features", "demo"),
    ):
        assert "demo" not in q.text
        assert "params.bucket" in q.text
    assert flux.latest_query("pumps", "demo").params["start"] == -timedelta(days=30)


def test_relative_and_iso_ranges() -> None:
    r = parse_range("-15m", "now", now=NOW)
    assert r.start == NOW - timedelta(minutes=15) and r.stop == NOW
    r = parse_range("-15d", None, now=NOW)
    assert r.seconds == 15 * 86400
    r = parse_range("2026-10-23T10:00:00Z", "2026-10-23T11:00:00+00:00", now=NOW)
    assert r.seconds == 3600


@pytest.mark.parametrize(
    "start,stop",
    [
        ("-1x", "now"),
        ("1h", "now"),
        ("-1h) |> drop(", "now"),
        ("yesterday", "now"),
        ("-1h", "-2h"),  # start after stop
        ("-91d", "now"),  # too long
        ("-999999d", "now"),
    ],
)
def test_bad_ranges_are_rejected(start: str, stop: str) -> None:
    with pytest.raises(InvalidInput):
        parse_range(start, stop, now=NOW)


def test_window_parsing() -> None:
    assert parse_window("auto", 3600) is None
    assert parse_window(None, 3600) is None
    assert parse_window("5m", 3600) == 300
    for bad in ("5", "5x", "1s", "-5m", "5m)"):
        with pytest.raises(InvalidInput):
            parse_window(bad, 3600)
    with pytest.raises(InvalidInput):
        parse_window("10s", 90 * 86400)  # too many points


def test_render_prepends_params_record_and_keeps_body_free_of_user_values() -> None:
    q = flux.series_query("pumps", "water", "demo", ["ph", "tds_ppm"], RNG, 30)
    text = q.render()
    first, _, body = text.partition("\n")
    assert first.startswith("params = {bucket: \"pumps\", measurement: \"water\", pump_id: \"demo\"")
    assert "start: 2026-10-23T11:00:00Z" in first and "stop: 2026-10-23T12:00:00Z" in first
    assert "every: 30s" in first and 'f0: "ph"' in first
    assert '"demo"' not in body and '"ph"' not in body and '"water"' not in body


def test_render_keeps_imports_first_and_handles_lists_and_negative_durations() -> None:
    text = flux.series_query("fused_features", flux.FUSED_MEASUREMENT, "demo", ["x"], RNG, 60, numeric_only=True).render()
    assert text.startswith('import "types"\nparams = {')
    assert "start: -2592000s" in flux.pumps_query("pumps").render()
    assert 'names: ["pumps", "fused_features"]' in flux.buckets_query(["pumps", "fused_features"]).render()


def test_render_refuses_unvalidated_strings() -> None:
    bad = flux.FluxQuery("from(bucket: params.b)", {"b": 'x") |> drop('})
    with pytest.raises(ValueError):
        bad.render()
