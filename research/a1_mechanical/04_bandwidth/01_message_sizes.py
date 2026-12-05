"""Step 4a: how many bytes does the A1 node send, and what would a gate save?

What is measured and what is not (read this first):
  * The export holds the decoded VALUES of every telemetry message, not the message
    TEXT. The size of each telemetry message is therefore ESTIMATED by rebuilding the
    JSON text the firmware writes (key names, envelope and number text). The number text
    is taken from the stored values; they carry at most 10 significant digits, which is
    what the firmware's JSON library (ArduinoJson 7) produces, so the stored text is
    treated as the sent text. Two things the export cannot tell are bounded instead of
    guessed: how the library writes whole numbers and small exponents, and how many digits
    the counters `seq` and `up_s` have.
  * The 5-minute raw captures and the 1 Hz cloud diagnostics are NOT in the export. Their
    sizes are ARITHMETIC from the firmware constants (sample rates, bytes per sample,
    chunk size, header size) and from the documented diagnostic message.
  * Sizes are application-layer MQTT bytes (MQTT header + topic + payload). TCP/IP, WiFi,
    TLS, keep-alive and reconnect traffic are not counted.
  * Scenario S3 is a SIMULATION: it assumes the node would send a telemetry message only
    when the substitute gate of step 3 opens. The current firmware sends every message.
  * No pump on/off log and no anomalous period exist, so "healthy versus anomalous"
    bytes cannot be measured. The three data splits are reported instead.

Firmware constants used (file in firmware/a1fw/include unless noted):
  mqtt_config.h        SITE_ID badulla, PUMP_ID test, NODE_ID a1, HEARTBEAT_INTERVAL_MS 30000
  raw_capture_config.h CAPTURE_INTERVAL_MS 300000, seconds per channel, chunk max 4096 B
  raw_capture.h        21-byte frame header, channel formats (float32, uint16, int16)
  config.h             ACCEL 1000 Hz, AE 5000 Hz, MIC 16000 Hz, CURRENT_DECIMATION 5
  cloud_diag.h         CLOUD_PUBLISH_MS 1000, topic nwsdb/badulla/pump1/a1/diag
"""
import json
import math
import re

import numpy as np
import pandas as pd

from paths import MODEL_TABLE, RESULTS, WIDE_FILE

MAIN_START_UTC = pd.Timestamp("2026-11-01 18:30", tz="UTC")     # 2026-11-02 00:00 UTC+05:30
SECONDS_PER_DAY = 86_400
GATE_PERCENTILE = 99.0                                          # as step 3 (main rule)

# ---- firmware constants -------------------------------------------------------------
TOPIC_TELEMETRY = "nwsdb/badulla/test/a1/telemetry"
TOPIC_RAW = "nwsdb/badulla/test/a1/raw"
TOPIC_DIAG = "nwsdb/badulla/pump1/a1/diag"
TELEMETRY_INTERVAL_S = 30
CAPTURE_INTERVAL_S = 300
DIAG_INTERVAL_S = 1
TS_LENGTH = len("2026-10-16T00:58:21.381Z")                      # fixed by the snprintf format
FRAME_HEADER = 21
CHUNK_MAX = 4096
# channel: (samples per second, seconds per capture, bytes per sample)
CHANNELS = {"accel_x": (1000, 1.5, 4), "accel_y": (1000, 1.5, 4), "accel_z": (1000, 1.5, 4),
            "ae": (5000, 1.0, 2), "current": (1000, 1.5, 4), "mic": (16000, 1.0, 2)}
SEQ_DIGITS = (1, 6)       # seq counts 30 s messages since boot: below 1,000,000 for < 347 days
UPS_DIGITS = (1, 7)       # up_s counts seconds since boot: below 10,000,000 for < 115 days
DIAG_EXAMPLE = ('{"ts":1791234567,"accel":0.012,"mic":null,"ae":250.0,"cur":null,'
                '"temp":27.3,"rssi":-58,"heap":152344,"up":1260}')       # docs/A1_SYSTEM_SPEC.md


def mqtt_overhead(topic: str, payload_len: int) -> int:
    """MQTT 3.1.1 PUBLISH at QoS 0: 1 byte header + remaining length + 2 + topic."""
    remaining = 2 + len(topic) + payload_len
    rl_bytes = 1 if remaining < 128 else 2 if remaining < 16384 else 3
    return 1 + rl_bytes + 2 + len(topic)


def chunked(total_bytes: int, topic: str) -> tuple:
    """Frames needed and bytes on the wire for one channel's data, as raw_capture.h splits it."""
    data_per_chunk = CHUNK_MAX - FRAME_HEADER
    chunks = math.ceil(total_bytes / data_per_chunk)
    wire = total_bytes + chunks * (FRAME_HEADER + mqtt_overhead(topic, CHUNK_MAX))
    return chunks, wire


def raw_capture_bytes() -> tuple:
    """One full capture (all channels): messages and bytes on the wire, as the firmware splits it."""
    messages = wire = 0
    for rate, seconds, width in CHANNELS.values():
        total = int(rate * seconds) * width
        samples_per_chunk = (CHUNK_MAX - FRAME_HEADER) // width      # whole samples per chunk
        chunks = math.ceil(int(rate * seconds) / samples_per_chunk)
        messages += chunks
        wire += total + chunks * (FRAME_HEADER + mqtt_overhead(TOPIC_RAW, CHUNK_MAX))
    return messages, wire


def continuous_raw_bytes_per_day(names=None) -> int:
    """Baseline: the named channels (default all) sent continuously at full rate,
    framed like raw_capture.h."""
    total = 0
    for name, (rate, _, width) in CHANNELS.items():
        if names is not None and name not in names:
            continue
        _, wire = chunked(rate * width * SECONDS_PER_DAY, TOPIC_RAW)
        total += wire
    return total


def value_text(series: pd.Series, lower: bool) -> pd.Series:
    """Number text as sent. lower=True: whole numbers without '.0', exponents without padding."""
    if not lower:
        return series
    out = series.str.replace(r"\.0$", "", regex=True)
    return out.str.replace(r"e([+-])0*(\d)", r"e\1\2", regex=True)


def telemetry_sizes(wide: pd.DataFrame) -> dict:
    """Estimated payload and wire bytes per telemetry message (lower and upper bound)."""
    cols = [c for c in wide.columns if c != "time_utc"]
    present = wide[cols] != ""
    key_len = pd.Series({c: len(c) for c in cols})
    n_fields = present.sum(axis=1)
    envelope_fixed = len('{"v":1,"site":"badulla","pump_id":"test","node":"a1","type":"telemetry",'
                         '"ts":"","seq":,"up_s":,"data":{}}') + TS_LENGTH
    out = {}
    for name, lower, seq_d, ups_d in (("lower", True, SEQ_DIGITS[0], UPS_DIGITS[0]),
                                      ("upper", False, SEQ_DIGITS[1], UPS_DIGITS[1])):
        text_len = wide[cols].apply(lambda s: value_text(s, lower).str.len()).where(present, 0)
        field_bytes = (text_len + (key_len + 3) * present.astype(int)).sum(axis=1)   # "key":value
        commas = (n_fields - 1).clip(lower=0)
        payload = envelope_fixed + seq_d + ups_d + field_bytes + commas
        wire = payload + payload.map(lambda n: mqtt_overhead(TOPIC_TELEMETRY, int(n)))
        out[name] = (payload, wire)
    return out


def diag_sizes() -> dict:
    """Cloud diagnostic message: documented example, with a lower and an upper bound."""
    example = len(DIAG_EXAMPLE)
    low = len('{"ts":1791234567,"accel":0,"mic":null,"ae":0,"cur":null,"temp":0,"rssi":-1,'
              '"heap":100000,"up":0}')
    high = len('{"ts":1791234567,"accel":0.012345678,"mic":null,"ae":250.5,"cur":null,'
               '"temp":27.34375,"rssi":-100,"heap":300000,"up":9999999}')
    return {name: (n, n + mqtt_overhead(TOPIC_DIAG, n))
            for name, n in (("lower", low), ("example", example), ("upper", high))}


def human(n: float) -> str:
    for unit, div in (("GB", 1e9), ("MB", 1e6), ("kB", 1e3)):
        if n >= div:
            return f"{n / div:,.2f} {unit}"
    return f"{n:,.0f} B"


def main() -> None:
    wide = pd.read_csv(WIDE_FILE, dtype=str, keep_default_na=False)
    wide["time"] = pd.to_datetime(wide["time_utc"], format="ISO8601", utc=True)
    wide = wide[wide["time"] >= MAIN_START_UTC].drop(columns="time").reset_index(drop=True)
    times = pd.to_datetime(wide["time_utc"], format="ISO8601", utc=True)
    per_day = times.dt.tz_convert("Asia/Colombo").dt.date.value_counts().sort_index()

    sizes = telemetry_sizes(wide)
    tele = {k: (float(v[0].mean()), float(v[1].mean())) for k, v in sizes.items()}   # payload, wire
    msgs_day = SECONDS_PER_DAY // TELEMETRY_INTERVAL_S
    caps_day = SECONDS_PER_DAY // CAPTURE_INTERVAL_S
    cap_msgs, cap_wire = raw_capture_bytes()
    diag = diag_sizes()
    cont = continuous_raw_bytes_per_day()

    # ---- gate simulation: telemetry sent only when the step 3 gate opens -------------
    table = pd.read_csv(MODEL_TABLE, index_col=0, keep_default_na=False, na_values=[""])
    split = table["split"].astype(str)
    threshold = np.percentile(table.loc[split == "train", "total_std"], GATE_PERCENTILE)
    gate = {}
    for s in ("train", "tune", "test"):
        m = split == s
        opened = int((table.loc[m, "total_std"] > threshold).sum())
        gate[s] = (opened, int(m.sum()))

    out = ["# Step 4a: bytes sent by the A1 node", "",
           "Application-layer MQTT bytes (header + topic + payload). Telemetry sizes are estimates",
           "rebuilt from the stored values; raw capture and cloud diagnostic sizes are arithmetic from",
           "firmware constants. Nothing here was measured on the wire.", "",
           "## Telemetry messages (node to Pi gateway, every 30 s)",
           f"- Messages in the main period: {len(wide):,}",
           f"- Messages per local day: median {int(per_day.median()):,}, minimum {int(per_day.min()):,}, "
           f"maximum {int(per_day.max()):,} (a full day at 30 s is {msgs_day:,})",
           "", "| Estimate | Payload per message | On the wire per message |", "|---|---:|---:|",
           f"| Lower bound | {tele['lower'][0]:,.0f} B | {tele['lower'][1]:,.0f} B |",
           f"| Upper bound | {tele['upper'][0]:,.0f} B | {tele['upper'][1]:,.0f} B |",
           "",
           "Bounds: lower = whole numbers written without '.0', exponents without padding, counters "
           f"`seq` and `up_s` with {SEQ_DIGITS[0]} and {UPS_DIGITS[0]} digit. Upper = number text as stored, "
           f"counters with {SEQ_DIGITS[1]} and {UPS_DIGITS[1]} digits.", ""]

    out += ["## Raw captures (node to Pi gateway, every 5 min; not in the export)",
            f"- Messages per capture: {cap_msgs}",
            f"- Bytes per capture on the wire: {cap_wire:,} ({human(cap_wire)})",
            f"- Captures per day: {caps_day}", "",
            "| Channel | Samples per capture | Bytes per sample | Data per capture |", "|---|---:|---:|---:|"]
    for name, (rate, seconds, width) in CHANNELS.items():
        out.append(f"| {name} | {int(rate * seconds):,} | {width} | {int(rate * seconds) * width:,} B |")

    out += ["", "## Cloud diagnostics (node to cloud broker, 1 Hz; not in the export)", "",
            "| Estimate | Payload | On the wire (before TLS) |", "|---|---:|---:|"]
    for name, (p, w) in diag.items():
        out.append(f"| {name} | {p} B | {w} B |")

    def day(link_msgs, wire):
        return link_msgs * wire

    s1 = {k: day(msgs_day, tele[k][1]) + caps_day * cap_wire for k in ("lower", "upper")}
    s2 = {k: day(msgs_day, tele[k][1]) for k in ("lower", "upper")}
    cloud = {k: (SECONDS_PER_DAY // DIAG_INTERVAL_S) * diag[k][1] for k in ("lower", "upper")}
    out += ["", "## Scenarios on the link to the Pi gateway (bytes per day, full duty)", "",
            "| Scenario | Lower | Upper | Per hour (mid) |", "|---|---:|---:|---:|",
            f"| S1 as deployed: telemetry every 30 s + raw capture every 5 min | {human(s1['lower'])} | "
            f"{human(s1['upper'])} | {human((s1['lower'] + s1['upper']) / 48)} |",
            f"| S2 telemetry only (raw captures off) | {human(s2['lower'])} | {human(s2['upper'])} | "
            f"{human((s2['lower'] + s2['upper']) / 48)} |",
            f"| S4 baseline: every channel continuously at full rate | {human(cont)} | {human(cont)} | "
            f"{human(cont / 24)} |"]
    out += ["", f"S3 (simulation): telemetry sent only when total_std is above {threshold:.4f} g "
                f"(99th percentile of training messages, as step 3), no raw capture, no heartbeat.", "",
            "| Split | Messages passed cleaning | Gate opens | Share | S3 bytes per day (lower to upper) |",
            "|---|---:|---:|---:|---:|"]
    s3 = {}
    for s, (opened, n) in gate.items():
        share = opened / n
        lo, hi = msgs_day * share * tele["lower"][1], msgs_day * share * tele["upper"][1]
        s3[s] = (lo, hi, share)
        out.append(f"| {s} | {n:,} | {opened:,} | {share:.2%} | {human(lo)} to {human(hi)} |")

    out += ["", "## Reduction factors (ratio of bytes per day, using the range of each scenario)", "",
            "| Comparison | Factor (lowest to highest) |", "|---|---:|",
            f"| S4 baseline / S1 as deployed | {cont / s1['upper']:,.0f} to {cont / s1['lower']:,.0f} |",
            f"| S4 baseline / S2 telemetry only | {cont / s2['upper']:,.0f} to {cont / s2['lower']:,.0f} |",
            f"| S2 telemetry only / S1 as deployed | {s2['lower'] / s1['upper']:.2f} to {s2['upper'] / s1['lower']:.2f} |"]
    for s, (lo, hi, share) in s3.items():
        if share > 0:
            out.append(f"| S2 / S3 on {s} messages | {s2['lower'] / hi:,.0f} to {s2['upper'] / lo:,.0f} |")
        else:
            out.append(f"| S2 / S3 on {s} messages | no message passed the gate |")
    subsets = {"all six channels (S4)": None,
               "without the microphone": ("accel_x", "accel_y", "accel_z", "ae", "current"),
               "accelerometer, 3 axes": ("accel_x", "accel_y", "accel_z"),
               "accelerometer, 1 axis": ("accel_x",)}
    out += ["", "## Sensitivity of the baseline: which channels are sent continuously", "",
            "| Raw baseline | Bytes per day | Baseline / S2 telemetry only | Baseline / S1 as deployed |",
            "|---|---:|---:|---:|"]
    for label, names in subsets.items():
        b = continuous_raw_bytes_per_day(names)
        out.append(f"| {label} | {human(b)} | {b / s2['upper']:,.0f} to {b / s2['lower']:,.0f} | "
                   f"{b / s1['upper']:,.0f} to {b / s1['lower']:,.0f} |")
    out += ["", "## Raw share of the as-deployed traffic",
            f"- Raw captures are {caps_day * cap_wire / s1['upper']:.0%} to "
            f"{caps_day * cap_wire / s1['lower']:.0%} of S1.", "",
            "## Cloud link (bytes per day, before TLS)",
            f"- {SECONDS_PER_DAY // DIAG_INTERVAL_S:,} messages per day: {human(cloud['lower'])} to {human(cloud['upper'])}",
            "", "## Settings", "```json",
            json.dumps({"gate_percentile": GATE_PERCENTILE, "gate_threshold_g": float(threshold),
                        "seq_digits": SEQ_DIGITS, "up_s_digits": UPS_DIGITS, "chunk_max": CHUNK_MAX,
                        "frame_header": FRAME_HEADER, "channels": CHANNELS}, indent=2), "```", ""]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "summary.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
