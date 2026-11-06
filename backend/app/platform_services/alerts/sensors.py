"""The nine physical sensors on a pump, and how to tell whether each one is healthy.

Adding a sensor later is an entry in SENSORS. Nothing else in the engine mentions a particular sensor.

Which fields feed a sensor, its physical range and which flags it reports come from the live data
(checked against the real InfluxDB on 2026-11-06). A1 (`mech`) carries the first five sensors, A2
(`water`) the last four.
"""

from __future__ import annotations

from dataclasses import dataclass

# Raw 12-bit ADC readings: 0 and 4095 mean "pinned to a rail", i.e. disconnected or saturated.
ADC_RAILS = (0.0, 4095.0)


@dataclass(frozen=True)
class Sensor:
    key: str
    label: str
    measurement: str  # mech (A1) or water (A2)
    fields: tuple[str, ...]  # the numeric fields that show this sensor is alive and sensible
    unit: str
    lo: float  # physical range; outside it a reading is impossible
    hi: float
    rails: tuple[float, ...] = ()  # exact values that mean a dead or disconnected sensor
    valid_flag: str | None = None  # the firmware's own "reading is valid" flag
    calibrated_flag: str | None = None
    # An event counter: it sits at zero when nothing happens, so a flat line is normal and its average has no
    # meaningful "usual spread". Counters skip the stuck check and the learned baseline (use a threshold
    # rule on them instead).
    counter: bool = False

    @property
    def flag_fields(self) -> tuple[str, ...]:
        return tuple(f for f in (self.valid_flag, self.calibrated_flag) if f)

    @property
    def all_fields(self) -> tuple[str, ...]:
        return self.fields + self.flag_fields


SENSORS: tuple[Sensor, ...] = (
    Sensor(
        "accelerometer", "Accelerometer", "mech",
        ("accel_x_rms", "accel_y_rms", "accel_z_rms"), "g", 0.0, 20.0,
    ),
    Sensor("current", "Current clamp", "mech", ("current_rms_raw",), "counts", 0.0, 4095.0, rails=ADC_RAILS),
    # Acoustic-emission hit counter: zero for long stretches on a quiet pump.
    Sensor("ae", "Acoustic emission", "mech", ("ae_cps",), "counts/s", 0.0, 10_000_000.0, counter=True),
    Sensor("mic", "Microphone", "mech", ("mic_spectral_centroid_hz",), "Hz", 0.0, 40_000.0),
    # 0.0625 degree steps: a DS18B20. It reads -127 when disconnected and 85 right after a power glitch.
    Sensor("temperature", "Temperature", "mech", ("temp_c",), "°C", -55.0, 125.0, rails=(-127.0, 85.0)),
    Sensor(
        "ph", "pH", "water", ("ph",), "pH", 0.0, 14.0,
        valid_flag="ph_valid", calibrated_flag="ph_calibrated",
    ),
    Sensor(
        "turbidity", "Turbidity", "water", ("turbidity_ntu",), "NTU", 0.0, 3000.0,
        valid_flag="turbidity_valid", calibrated_flag="turbidity_calibrated",
    ),
    # The firmware reports no calibrated flag for TDS, so only tds_valid is watched.
    Sensor("tds", "TDS", "water", ("tds_raw",), "counts", 0.0, 4095.0, rails=ADC_RAILS, valid_flag="tds_valid"),
    # Flow is in raw pulses until calibrated; "not calibrated" is expected, so only flow_valid is watched.
    # A pump with no flow reads zero pulses for hours: a flat line is normal.
    Sensor("flow", "Flow", "water", ("flow_pulses",), "pulses", 0.0, 1_000_000.0, valid_flag="flow_valid",
           counter=True),
)  # fmt: skip

BY_KEY = {s.key: s for s in SENSORS}
NODE_OF = {"mech": "a1", "water": "a2"}


def fields_of(measurement: str) -> list[str]:
    """Every field that must be read from one measurement to judge all of its sensors."""
    out: list[str] = []
    for s in SENSORS:
        if s.measurement == measurement:
            out.extend(f for f in s.all_fields if f not in out)
    return out


def watched_fields() -> dict[str, list[str]]:
    """Per measurement, the numeric fields that get a learned baseline (not flags, not event counters)."""
    out: dict[str, list[str]] = {}
    for s in SENSORS:
        if not s.counter:
            out.setdefault(s.measurement, []).extend(s.fields)
    return out
