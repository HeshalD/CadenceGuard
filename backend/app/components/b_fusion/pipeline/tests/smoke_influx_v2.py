"""
smoke_influx_v2.py  --  READ-ONLY smoke test against the real InfluxDB 2.x (via the SSH tunnel).

Health check, then a 1-row read of each measurement from the last 24 h.
Skips with a clear message if INFLUX_TOKEN is missing or the tunnel is down.
Writes nothing.

Run:  python tests\\smoke_influx_v2.py
"""

import socket
import sys
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))

import pandas as pd

import settings_live as cfg


def tunnel_up(timeout=3.0):
    u = urlparse(cfg.get_url())
    try:
        with socket.create_connection((u.hostname, u.port or 80), timeout=timeout):
            return True
    except OSError:
        return False


def main():
    if not cfg.token_set(cfg.TOKEN_READ):
        print(f"SKIPPED: {cfg.TOKEN_READ} is not set.")
        return 0
    if not tunnel_up():
        print(f"SKIPPED: {cfg.TUNNEL_MESSAGE}")
        return 0

    import influx_v2_io as io

    client = io.get_client()
    ok, msg = io.health_check(client)
    print(("OK    " if ok else "FAILED ") + msg)
    if not ok:
        return 1

    stop = pd.Timestamp.now(tz="UTC")
    start = stop - pd.Timedelta(hours=24)
    for measurement in (cfg.MEASUREMENT_MECH, cfg.MEASUREMENT_WATER):
        keys = io.field_keys(measurement, start, stop, client)
        df = io.read_measurement(measurement, start, stop, client=client)
        print(f"\n{measurement}: {len(keys)} field keys in the last 24 h; {len(df)} rows read "
              f"(pump_id={cfg.get_pump_id()!r}, site={cfg.get_site()!r})")
        if keys:
            print("  fields:", ", ".join(keys))
        if df.empty:
            print("  (empty result: handled without error)")
        else:
            print("  newest row:", df.index[-1], "| columns:", len(df.columns))
    client.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
