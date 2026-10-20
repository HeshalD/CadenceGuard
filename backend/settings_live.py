"""
settings_live.py

Configuration for the live_v2 data source (InfluxDB 2.x, Flux). Everything comes
from os.environ; .env is never read here. Tokens are only ever tested for
presence (token_set), never returned, printed or logged.

Time convention for all live modules: tz-aware UTC.
"""

from paths import DATA

import os
import sys

# ------------------------------------------------------------------ data source
SOURCES = ("replay_v3", "live_v2")
DEFAULT_SOURCE = "replay_v3"


def resolve_source(cli_value=None):
    """CLI value wins, then env DATA_SOURCE, then the default (replay_v3)."""
    value = (cli_value or os.environ.get("DATA_SOURCE") or DEFAULT_SOURCE).strip().lower()
    if value not in SOURCES:
        raise ValueError(f"Unknown data source {value!r}. Use one of {SOURCES}.")
    return value


# ------------------------------------------------------------------ InfluxDB 2 connection
DEFAULT_URL = "http://localhost:8087"
DEFAULT_ORG = "cadenceguard"
DEFAULT_BUCKET = "pumps"
DEFAULT_OUT_BUCKET = "fused_features"
MEASUREMENT_MECH = "mech"
MEASUREMENT_WATER = "water"
OUT_MEASUREMENT = "fused_features"
HTTP_TIMEOUT_MS = 15_000
TUNNEL_MESSAGE = "InfluxDB not reachable. Is the SSH tunnel window open?"


def get_url():
    return os.environ.get("INFLUX_URL", DEFAULT_URL)


def get_org():
    return os.environ.get("INFLUX_ORG", DEFAULT_ORG)


def get_bucket():
    """Raw (read-only) bucket."""
    return os.environ.get("INFLUX_BUCKET", DEFAULT_BUCKET)


def get_out_bucket():
    """Output bucket: the only bucket anything may be written to."""
    return os.environ.get("INFLUX_OUT_BUCKET", DEFAULT_OUT_BUCKET)


def get_pump_id():
    return os.environ.get("PUMP_ID", "test")


def get_site():
    return os.environ.get("SITE_ID", "badulla")


PLACEHOLDER_PUMP_ID = "test"


def is_placeholder_pump(pump_id=None):
    return (pump_id if pump_id is not None else get_pump_id()) == PLACEHOLDER_PUMP_ID


# ------------------------------------------------------------------ tokens (presence only)
TOKEN_READ = "INFLUX_TOKEN"
TOKEN_WRITE = "INFLUX_WRITE_TOKEN"
TOKEN_READ_OUT = "INFLUX_READ_OUT_TOKEN"


def token_set(name):
    """True if the env var is set and non-empty. The value is never exposed here."""
    return bool(os.environ.get(name))


def _token_value(name):
    # Private: only the two client factories use the value, to build a client.
    return os.environ.get(name, "")


def require_token(name, purpose):
    """Print a clear message and exit if the token env var is missing."""
    if not token_set(name):
        sys.exit(f"{name} is not set ({purpose}). Set it in this shell and try again.")


def scrub(text):
    """Remove any token value from a message before it is printed or logged."""
    text = str(text)
    for name in (TOKEN_READ, TOKEN_WRITE, TOKEN_READ_OUT):
        value = _token_value(name)
        if value:
            text = text.replace(value, "***")
    return text


# ------------------------------------------------------------------ pipeline constants
FEATURE_VERSION = os.environ.get("FEATURE_VERSION", "v1")
DATA_SOURCE_TAG = "live"

LIVE_DIR = DATA / "live"
CACHE_DIR = LIVE_DIR / "cache"
STATE_FILE_LIVE = LIVE_DIR / "pipeline_state_live.json"
BASELINE_FILE_REAL = LIVE_DIR / "baseline_stats_real.json"
OUTPUT_CSV_LIVE = LIVE_DIR / "fused_features.csv"
WEATHER_CSV = LIVE_DIR / "weather_recent.csv"

MSG_CADENCE_S = 30
MIN_MSGS_PER_BIN = 6        # of 10 expected per 5-min bin
GRACE_S = 120               # wall-clock grace before a bin is finalized with NaN for a silent stream
FFILL_LIMIT_BINS = 2
LOOKBACK_HOURS = 25
DEFAULT_START_OFFSET_HOURS = 26
POLL_S = 60
CACHE_OVERLAP_MIN = 5       # each cycle re-reads from (newest cached ts - this)
PASSTHROUGH = True
