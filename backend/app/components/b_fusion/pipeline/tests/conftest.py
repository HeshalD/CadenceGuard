import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
for p in (ROOT / "streaming", ROOT / "data_prep"):
    sys.path.insert(0, str(p))

FIXTURES = Path(__file__).resolve().parent / "fixtures"

LIVE_ENV = ["DATA_SOURCE", "INFLUX_URL", "INFLUX_ORG", "INFLUX_BUCKET", "INFLUX_OUT_BUCKET",
            "INFLUX_TOKEN", "INFLUX_WRITE_TOKEN", "INFLUX_READ_OUT_TOKEN", "PUMP_ID", "SITE_ID"]


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in LIVE_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def load_fixture():
    """Load a CSV that mimics the pivoted Flux output: UTC DatetimeIndex, one column per field."""
    def _load(name):
        df = pd.read_csv(FIXTURES / name)
        df.index = pd.DatetimeIndex(pd.to_datetime(df.pop("_time"), utc=True), name="time")
        return df
    return _load
