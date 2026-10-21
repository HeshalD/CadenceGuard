from influxdb_client import InfluxDBClient

from app.core.config import get_settings


def get_influx_client() -> InfluxDBClient:
    """Create an InfluxDB client (lazy: nothing connects at import time)."""
    s = get_settings()
    return InfluxDBClient(url=s.influx_url, token=s.influx_token, org=s.influx_org)
