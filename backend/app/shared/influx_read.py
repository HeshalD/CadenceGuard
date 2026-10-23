"""Read-only InfluxDB client shared by the monitoring API.

One client per process, created at startup and closed at shutdown. It is built
from INFLUX_READ_TOKEN only and the code that uses it only ever calls the query
API, so this process cannot write, delete or alter data.
"""

from influxdb_client import InfluxDBClient

from app.core.config import get_settings

_client: InfluxDBClient | None = None


def open_read_client() -> InfluxDBClient:
    """Create the shared client (no network I/O happens here)."""
    global _client
    if _client is None:
        s = get_settings()
        _client = InfluxDBClient(
            url=s.influx_url,
            token=s.influx_read_token.get_secret_value(),
            org=s.influx_org,
            timeout=s.influx_timeout_ms,
            debug=False,  # debug logging would echo the Authorization header
        )
    return _client


def get_read_client() -> InfluxDBClient:
    return _client if _client is not None else open_read_client()


def close_read_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None
