"""
smoke_influx_v2_write.py  --  WRITES ONE POINT to the OUTPUT bucket. Run it yourself.

Measurement "write_smoke", tag pump_id=test, one float field, into INFLUX_OUT_BUCKET
(through influx_v2_writer, so the "never the raw bucket" guard applies). Skips with a
clear message if INFLUX_WRITE_TOKEN is missing or the tunnel is down.

Run:  python tests\\smoke_influx_v2_write.py

Delete the point afterwards (run on the server / wherever the influx CLI is configured):
  influx delete --org cadenceguard --bucket fused_features ^
      --start 1970-01-01T00:00:00Z --stop 2100-01-01T00:00:00Z ^
      --predicate "_measurement=\\"write_smoke\\""
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "streaming"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd

import settings_live as cfg
from smoke_influx_v2 import tunnel_up


def main():
    if not cfg.token_set(cfg.TOKEN_WRITE):
        print(f"SKIPPED: {cfg.TOKEN_WRITE} is not set.")
        return 0
    if not tunnel_up():
        print(f"SKIPPED: {cfg.TUNNEL_MESSAGE}")
        return 0

    from influxdb_client import Point, WritePrecision
    import influx_v2_writer as iw

    ts = pd.Timestamp.now(tz="UTC").floor("s")
    point = (Point("write_smoke").tag("pump_id", "test").field("value", 1.0)
             .time(ts.to_pydatetime(), WritePrecision.S))
    writer = iw.Writer()
    try:
        writer._write_batch([point], writer.bucket)          # bucket guard runs before the write
    except Exception as e:
        print(f"FAILED: {type(e).__name__}: {cfg.scrub(e)}")
        return 1
    finally:
        writer.close()
    print(f"OK: wrote 1 point to bucket {cfg.get_out_bucket()!r}: write_smoke,pump_id=test value=1.0 @ {ts}")
    print("Delete it with:")
    print(f'  influx delete --org {cfg.get_org()} --bucket {cfg.get_out_bucket()} '
          f'--start {ts:%Y-%m-%dT%H:%M:%SZ} --stop {ts + pd.Timedelta(seconds=1):%Y-%m-%dT%H:%M:%SZ} '
          f'--predicate "_measurement=\\"write_smoke\\""')
    return 0


if __name__ == "__main__":
    sys.exit(main())
