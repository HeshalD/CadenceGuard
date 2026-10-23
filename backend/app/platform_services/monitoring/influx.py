"""Thin read-only wrapper around the shared InfluxDB client.

Only the query API is used. Connection failures and auth problems are turned
into typed errors with messages that are safe to show in the browser (no
tokens, no stack traces).
"""

import json
import logging
from typing import Any, Protocol

from influxdb_client.rest import ApiException
from urllib3.exceptions import HTTPError as Urllib3HTTPError

from .flux import FluxQuery

log = logging.getLogger(__name__)


class InfluxError(Exception):
    status_code = 503

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class InfluxUnavailable(InfluxError):
    status_code = 503


class InfluxUnauthorized(InfluxError):
    status_code = 503


class BucketNotReadable(InfluxError):
    status_code = 404


class InfluxQueryFailed(InfluxError):
    status_code = 502


class ClientLike(Protocol):
    """The slice of influxdb_client.InfluxDBClient this module uses (query + ping only)."""

    def query_api(self, *args: Any, **kwargs: Any) -> Any: ...
    def ping(self) -> bool: ...


class InfluxReader:
    def __init__(self, client: ClientLike, org: str) -> None:
        self._client = client
        self._org = org

    def ping(self) -> bool:
        try:
            return bool(self._client.ping())
        except Exception:  # ping must never raise
            return False

    def query(self, q: FluxQuery, bucket_label: str = "pumps") -> list[dict[str, Any]]:
        """Run a query and return every record as a plain dict."""
        try:
            tables = self._client.query_api().query(q.render(), org=self._org)
        except ApiException as exc:
            raise _map_api_exception(exc, bucket_label) from None
        except (Urllib3HTTPError, ConnectionError, OSError) as exc:
            log.warning("InfluxDB unreachable: %s", type(exc).__name__)
            raise InfluxUnavailable(
                "InfluxDB is unreachable. Check that it is running and that INFLUX_URL "
                "points at it (an SSH tunnel may be needed)."
            ) from None
        rows: list[dict[str, Any]] = []
        for table in tables:
            for record in table.records:
                rows.append(dict(record.values))
        return rows


def _error_message(exc: ApiException) -> str:
    """InfluxDB's own error text (never contains the token); trimmed for display."""
    body = getattr(exc, "body", None)
    if isinstance(body, bytes):
        body = body.decode("utf-8", "replace")
    if isinstance(body, str):
        try:
            body = json.loads(body).get("message", body)
        except (ValueError, AttributeError):
            pass
        return str(body).strip()[:400]
    return str(getattr(exc, "reason", "") or "no details")


def _map_api_exception(exc: ApiException, bucket_label: str) -> InfluxError:
    status = getattr(exc, "status", None)
    body = (getattr(exc, "body", "") or "").lower() if isinstance(getattr(exc, "body", ""), str) else ""
    log.warning("InfluxDB API error status=%s: %s", status, _error_message(exc))
    if status in (401, 403):
        if "bucket" in body:
            return BucketNotReadable(f"The {bucket_label} bucket is not readable with this token.")
        return InfluxUnauthorized(
            "InfluxDB rejected the read token. Check INFLUX_READ_TOKEN and INFLUX_ORG."
        )
    if status == 404:
        return BucketNotReadable(f"The {bucket_label} bucket was not found or is not readable.")
    if status is not None and status >= 500:
        return InfluxUnavailable(f"InfluxDB returned an error ({status}). Try again shortly.")
    return InfluxQueryFailed(f"InfluxDB could not run the query ({status}): {_error_message(exc)}")
