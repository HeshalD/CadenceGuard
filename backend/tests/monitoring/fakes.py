"""A fake influxdb-client: records every query and answers from canned rows."""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any


def parse_params(query: str) -> dict[str, str]:
    """Read back the `params = {k: v, ...}` record that FluxQuery.render() prepends."""
    m = re.search(r"^params = \{(.*)\}$", query, re.MULTILINE)
    if not m:
        return {}
    items = re.findall(r'(\w+): ("[^"]*"|[^,]+)', m.group(1))
    return {k: v.strip().strip('"') for k, v in items}


@dataclass
class FakeRecord:
    values: dict[str, Any]


@dataclass
class FakeTable:
    records: list[FakeRecord]


@dataclass
class FakeQueryApi:
    responder: Callable[[str, dict], list[dict[str, Any]]]
    calls: list[tuple[str, dict]] = field(default_factory=list)

    def query(self, query: str, org: str | None = None) -> list[FakeTable]:
        params = parse_params(query)
        self.calls.append((query, params))
        rows = self.responder(query, params)
        return [FakeTable([FakeRecord(r) for r in rows])]


class FakeClient:
    def __init__(self, responder: Callable[[str, dict], list[dict[str, Any]]], reachable: bool = True):
        self.api = FakeQueryApi(responder)
        self.reachable = reachable

    def query_api(self) -> FakeQueryApi:
        return self.api

    def ping(self) -> bool:
        return self.reachable

    def close(self) -> None:
        pass


class RaisingClient(FakeClient):
    def __init__(self, exc: Exception):
        def boom(_q: str, _p: dict) -> list[dict[str, Any]]:
            raise exc

        super().__init__(boom)
