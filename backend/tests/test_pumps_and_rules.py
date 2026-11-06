"""Pump registry and alert rules against a real, throwaway PostgreSQL (same safety rule as the other
database tests: DATABASE_URL must name a database ending in _test)."""

import importlib
import os
import uuid
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from app.main import app
from app.platform_services.monitoring.influx import InfluxUnauthorized, InfluxUnavailable
from app.platform_services.monitoring.schemas import PumpOut as InfluxPump
from app.platform_services.monitoring.schemas import PumpsOut

# Fixtures and helpers shared with the sign-in tests.
from tests.test_auth_flow import ADMIN, auth, client, db, db_engine, login, make_user  # noqa: F401

DB_URL = os.environ.get("DATABASE_URL", "")
pytestmark = [
    pytest.mark.real_auth,
    pytest.mark.skipif(
        not (DB_URL.startswith("postgresql") and (make_url(DB_URL).database or "").endswith("_test")),
        reason="needs DATABASE_URL pointing at a throwaway PostgreSQL database whose name ends in _test",
    ),
]

# `app.platform_services.pumps.router` as an attribute path is the APIRouter (the package re-exports it),
# so patch the module itself.
pumps_router_module = importlib.import_module("app.platform_services.pumps.router")

PUMP = {"pump_id": "P1", "name": "Intake pump 1", "site": "Badulla", "description": "Main intake"}
RULE = {"name": "Bearing too hot", "measurement": "mech", "field": "temp_c", "op": "gt", "threshold": 80}


@pytest.fixture()
def admin(db, client):  # noqa: F811
    make_user(db)
    return auth(login(client))


def as_role(db, role: str):  # noqa: F811
    make_user(db, email=f"{role}@example.com", role=role)
    c = TestClient(app, base_url="https://testserver")
    return c, auth(login(c, email=f"{role}@example.com"))


def count(db_engine, sql: str, **params) -> int:  # noqa: F811
    with db_engine.connect() as c:
        return c.execute(text(sql), params).scalar_one()


def add_pump(client, headers, **over):  # noqa: F811
    r = client.post("/api/v1/pumps", headers=headers, json={**PUMP, **over})
    assert r.status_code == 201, r.text
    return r.json()


def add_rule(client, headers, **over):  # noqa: F811
    r = client.post("/api/v1/alerts/rules", headers=headers, json={**RULE, **over})
    assert r.status_code == 201, r.text
    return r.json()


# ---------------------------------------------------------------- permissions


@pytest.mark.parametrize("role", ["viewer", "operator"])
def test_everyone_signed_in_can_read_but_only_admins_can_change(db, client, admin, role) -> None:  # noqa: F811
    pump = add_pump(client, admin)
    rule = add_rule(client, admin)
    c, h = as_role(db, role)

    assert c.get("/api/v1/pumps", headers=h).status_code == 200
    assert c.get(f"/api/v1/pumps/{pump['id']}", headers=h).status_code == 200
    assert c.get("/api/v1/alerts/rules", headers=h).status_code == 200
    assert c.get(f"/api/v1/alerts/rules/{rule['id']}", headers=h).status_code == 200

    assert c.post("/api/v1/pumps", headers=h, json=PUMP).status_code == 403
    assert c.patch(f"/api/v1/pumps/{pump['id']}", headers=h, json={"name": "x"}).status_code == 403
    assert c.delete(f"/api/v1/pumps/{pump['id']}", headers=h).status_code == 403
    assert c.get("/api/v1/pumps/discovered", headers=h).status_code == 403
    assert c.post("/api/v1/alerts/rules", headers=h, json=RULE).status_code == 403
    assert c.patch(f"/api/v1/alerts/rules/{rule['id']}", headers=h, json={"threshold": 1}).status_code == 403
    assert c.delete(f"/api/v1/alerts/rules/{rule['id']}", headers=h).status_code == 403


def test_anonymous_gets_nothing(client) -> None:  # noqa: F811
    for path in ("/api/v1/pumps", "/api/v1/alerts/rules"):
        assert client.get(path).status_code == 401


# ---------------------------------------------------------------------- pumps


def test_admin_registers_lists_edits_and_deactivates_a_pump(db, client, admin) -> None:  # noqa: F811
    pump = add_pump(client, admin, site="  ", description="")
    assert pump["pump_id"] == "P1" and pump["is_active"] is True and pump["rule_count"] == 0
    assert pump["site"] is None and pump["description"] is None  # blanks are stored as nothing

    edited = client.patch(
        f"/api/v1/pumps/{pump['id']}",
        headers=admin,
        json={"name": "  Renamed ", "site": "Kandy", "is_active": False, "pump_id": "HACKED"},
    )
    assert edited.status_code == 200
    body = edited.json()
    assert body["name"] == "Renamed" and body["site"] == "Kandy" and body["is_active"] is False
    assert body["pump_id"] == "P1"  # the Influx link can never be changed

    cleared = client.patch(f"/api/v1/pumps/{pump['id']}", headers=admin, json={"site": None})
    assert cleared.json()["site"] is None
    assert [p["pump_id"] for p in client.get("/api/v1/pumps", headers=admin).json()] == ["P1"]


def test_pump_validation(db, client, admin) -> None:  # noqa: F811
    add_pump(client, admin)
    post = lambda body: client.post("/api/v1/pumps", headers=admin, json=body).status_code  # noqa: E731
    assert post({**PUMP}) == 409  # already registered
    for bad_id in ("has space", "semi;colon", 'quo"te', "", "x" * 65, "ünïcode"):
        assert post({**PUMP, "pump_id": bad_id}) == 422, bad_id
    assert post({**PUMP, "pump_id": "P2", "name": ""}) == 422
    assert post({**PUMP, "pump_id": "P2", "name": "   "}) == 422
    assert client.patch(f"/api/v1/pumps/{uuid.uuid4()}", headers=admin, json={"name": "x"}).status_code == 404
    assert client.get(f"/api/v1/pumps/{uuid.uuid4()}", headers=admin).status_code == 404
    assert client.get("/api/v1/pumps/not-a-uuid", headers=admin).status_code == 422


def test_active_pumps_are_listed_before_inactive_ones(db, client, admin) -> None:  # noqa: F811
    a = add_pump(client, admin, pump_id="A", name="Zeta")
    add_pump(client, admin, pump_id="B", name="Alpha")
    client.patch(f"/api/v1/pumps/{a['id']}", headers=admin, json={"is_active": False})
    assert [p["pump_id"] for p in client.get("/api/v1/pumps", headers=admin).json()] == ["B", "A"]


def test_deleting_a_pump_removes_its_rules_but_not_global_ones(db, db_engine, client, admin) -> None:  # noqa: F811
    pump = add_pump(client, admin)
    other = add_pump(client, admin, pump_id="P2", name="Other")
    add_rule(client, admin, name="specific", pump_id=pump["id"])
    add_rule(client, admin, name="other pump", pump_id=other["id"])
    add_rule(client, admin, name="global")
    assert client.delete(f"/api/v1/pumps/{pump['id']}", headers=admin).status_code == 204
    names = {r["name"] for r in client.get("/api/v1/alerts/rules", headers=admin).json()}
    assert names == {"other pump", "global"}
    assert count(db_engine, "SELECT count(*) FROM audit_log WHERE action='pump_deleted' AND detail='rules_deleted=1'") == 1
    assert client.delete(f"/api/v1/pumps/{pump['id']}", headers=admin).status_code == 404


def test_rule_count_counts_only_that_pumps_own_rules(db, client, admin) -> None:  # noqa: F811
    pump = add_pump(client, admin)
    add_rule(client, admin, name="a", pump_id=pump["id"])
    add_rule(client, admin, name="b", pump_id=pump["id"])
    add_rule(client, admin, name="global")
    assert client.get(f"/api/v1/pumps/{pump['id']}", headers=admin).json()["rule_count"] == 2
    assert client.get("/api/v1/pumps", headers=admin).json()[0]["rule_count"] == 2


def test_discovered_pumps_excludes_registered_ones(db, client, admin, monkeypatch) -> None:  # noqa: F811
    seen = datetime(2026, 11, 6, 8, 0, tzinfo=timezone.utc)

    def influx(pid: str, site: str | None = "Badulla") -> InfluxPump:
        return InfluxPump(pump_id=pid, site=site, is_simulated=pid == "test", nodes=["a1", "a2"], last_seen=seen)

    fake = SimpleNamespace(pumps=lambda: PumpsOut(pumps=[influx("P1"), influx("P7"), influx("test", None)]))
    monkeypatch.setattr(pumps_router_module, "monitoring_service", lambda: fake)
    add_pump(client, admin)  # P1 is already registered

    r = client.get("/api/v1/pumps/discovered", headers=admin)
    assert r.status_code == 200
    assert {p["pump_id"] for p in r.json()} == {"P7", "test"}
    assert next(p for p in r.json() if p["pump_id"] == "test")["is_simulated"] is True


def test_discovered_pumps_passes_influx_trouble_through_like_the_monitoring_api(db, client, admin, monkeypatch) -> None:  # noqa: F811
    for error_class, expected in ((InfluxUnavailable, 503), (InfluxUnauthorized, InfluxUnauthorized.status_code)):

        def boom(cls=error_class):
            raise cls("Influx says no")

        monkeypatch.setattr(pumps_router_module, "monitoring_service", lambda: SimpleNamespace(pumps=boom))
        r = client.get("/api/v1/pumps/discovered", headers=admin)
        assert r.status_code == expected and r.json()["detail"] == "Influx says no"


# ---------------------------------------------------------------------- rules


def test_create_rule_applies_sensible_defaults(db, client, admin) -> None:  # noqa: F811
    rule = add_rule(client, admin)
    assert rule["pump_id"] is None  # applies to every pump
    assert (rule["kind"], rule["agg"], rule["window_s"], rule["severity"]) == ("threshold", "last", 300, "warning")
    assert (rule["for_s"], rule["cooldown_s"], rule["is_enabled"]) == (0, 900, True)


def test_a_rule_can_belong_to_one_pump_and_be_an_ml_score_rule(db, client, admin) -> None:  # noqa: F811
    pump = add_pump(client, admin)
    rule = add_rule(
        client, admin, name="Anomaly", pump_id=pump["id"], kind="ml_score", measurement="fused_features",
        field="anomaly_score", agg="max", window_s=600, op="gte", threshold=0.8, severity="critical", for_s=120,
    )  # fmt: skip
    assert rule["pump_id"] == pump["id"] and rule["kind"] == "ml_score" and rule["threshold"] == 0.8


@pytest.mark.parametrize(
    "over,fragment",
    [
        ({"field": "not_a_field"}, "not a known mech field"),
        ({"measurement": "water", "field": "temp_c"}, "not a known water field"),  # a mech field on water
        ({"measurement": "water", "field": "ph_valid"}, "true/false flag"),
        ({"measurement": "mech", "field": "temp_c;drop"}, None),  # fails the format check
        ({"op": "equals"}, None),
        ({"agg": "median"}, None),
        ({"severity": "fatal"}, None),
        ({"kind": "magic"}, None),
        ({"measurement": "nope"}, None),
        ({"threshold": "inf"}, None),
        ({"threshold": "nan"}, None),
        ({"window_s": 5}, None),
        ({"window_s": 90_000}, None),
        ({"for_s": -1}, None),
        ({"cooldown_s": 10**9}, None),
        ({"name": ""}, None),
        ({"name": "   "}, "Name is required"),
        ({"pump_id": str(uuid.uuid4())}, "No such pump"),
    ],
)
def test_invalid_rules_are_refused(db, client, admin, over, fragment) -> None:  # noqa: F811
    r = client.post("/api/v1/alerts/rules", headers=admin, json={**RULE, **over})
    assert r.status_code == 422, r.text
    if fragment:
        assert fragment in r.text
    assert client.get("/api/v1/alerts/rules", headers=admin).json() == []  # nothing half-saved


def test_fused_feature_fields_are_checked_for_format_only(db, client, admin) -> None:  # noqa: F811
    add_rule(client, admin, measurement="fused_features", field="whatever_b_adds_later")
    r = client.post("/api/v1/alerts/rules", headers=admin, json={**RULE, "measurement": "fused_features", "field": "bad field"})
    assert r.status_code == 422


def test_listing_rules_by_pump_includes_global_rules_unless_asked_not_to(db, client, admin) -> None:  # noqa: F811
    p1 = add_pump(client, admin)
    p2 = add_pump(client, admin, pump_id="P2", name="Two")
    add_rule(client, admin, name="p1 only", pump_id=p1["id"])
    add_rule(client, admin, name="p2 only", pump_id=p2["id"])
    add_rule(client, admin, name="everywhere")
    names = lambda q: {r["name"] for r in client.get(f"/api/v1/alerts/rules{q}", headers=admin).json()}  # noqa: E731
    assert names("") == {"p1 only", "p2 only", "everywhere"}
    assert names(f"?pump_id={p1['id']}") == {"p1 only", "everywhere"}
    assert names(f"?pump_id={p1['id']}&include_global=false") == {"p1 only"}


def test_rules_list_most_severe_first(db, client, admin) -> None:  # noqa: F811
    add_rule(client, admin, name="a-info", severity="info")
    add_rule(client, admin, name="b-warning", severity="warning")
    add_rule(client, admin, name="c-critical", severity="critical")
    assert [r["severity"] for r in client.get("/api/v1/alerts/rules", headers=admin).json()] == ["critical", "warning", "info"]


def test_updating_a_rule_changes_only_what_was_sent(db, client, admin) -> None:  # noqa: F811
    rule = add_rule(client, admin)
    r = client.patch(f"/api/v1/alerts/rules/{rule['id']}", headers=admin, json={"threshold": 95, "is_enabled": False})
    assert r.status_code == 200
    body = r.json()
    assert body["threshold"] == 95 and body["is_enabled"] is False
    assert (body["name"], body["field"], body["op"], body["severity"]) == (rule["name"], "temp_c", "gt", "warning")


def test_updating_validates_the_combined_rule(db, db_engine, client, admin) -> None:  # noqa: F811
    rule = add_rule(client, admin)
    url = f"/api/v1/alerts/rules/{rule['id']}"
    assert client.patch(url, headers=admin, json={"measurement": "water"}).status_code == 422  # temp_c is not a water field
    assert client.patch(url, headers=admin, json={"field": "nope"}).status_code == 422
    assert client.patch(url, headers=admin, json={"measurement": "water", "field": "ph_raw"}).status_code == 200
    assert client.patch(url, headers=admin, json={"threshold": None}).status_code == 422  # required values cannot be cleared
    assert client.patch(url, headers=admin, json={"name": " "}).status_code == 422
    assert client.patch(url, headers=admin, json={"pump_id": str(uuid.uuid4())}).status_code == 422
    after = client.get(url, headers=admin).json()
    assert (after["measurement"], after["field"], after["threshold"]) == ("water", "ph_raw", 80)  # failures changed nothing


def test_a_rule_can_be_moved_to_a_pump_and_back_to_global(db, client, admin) -> None:  # noqa: F811
    pump = add_pump(client, admin)
    rule = add_rule(client, admin)
    url = f"/api/v1/alerts/rules/{rule['id']}"
    assert client.patch(url, headers=admin, json={"pump_id": pump["id"]}).json()["pump_id"] == pump["id"]
    assert client.patch(url, headers=admin, json={"pump_id": None}).json()["pump_id"] is None


def test_delete_rule_and_missing_rules(db, client, admin) -> None:  # noqa: F811
    rule = add_rule(client, admin)
    assert client.delete(f"/api/v1/alerts/rules/{rule['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/v1/alerts/rules/{rule['id']}", headers=admin).status_code == 404
    assert client.delete(f"/api/v1/alerts/rules/{rule['id']}", headers=admin).status_code == 404
    assert client.patch(f"/api/v1/alerts/rules/{rule['id']}", headers=admin, json={"threshold": 1}).status_code == 404


def test_the_database_itself_refuses_nonsense_rules(db, db_engine) -> None:  # noqa: F811
    """Defence in depth: even a bug or a hand-run SQL statement cannot store an invalid rule."""
    base = "INSERT INTO alert_rules (name, measurement, field, op, threshold {cols}) VALUES ('x', :m, :f, :o, 1 {vals})"
    ok = {"m": "mech", "f": "temp_c", "o": "gt"}
    with db_engine.begin() as c:
        c.execute(text(base.format(cols="", vals="")), ok)
    for bad in (
        {**ok, "o": "eq"},  # not one of gt/gte/lt/lte
        {**ok, "m": "other"},
        {**ok, "f": "bad field"},
    ):
        with pytest.raises(IntegrityError), db_engine.begin() as c:
            c.execute(text(base.format(cols="", vals="")), bad)
    with pytest.raises(IntegrityError), db_engine.begin() as c:
        c.execute(text("INSERT INTO pumps (pump_id, name) VALUES ('bad id', 'x')"))


def test_changes_are_audited(db, db_engine, client, admin) -> None:  # noqa: F811
    pump = add_pump(client, admin)
    rule = add_rule(client, admin)
    client.patch(f"/api/v1/pumps/{pump['id']}", headers=admin, json={"name": "New"})
    client.patch(f"/api/v1/alerts/rules/{rule['id']}", headers=admin, json={"threshold": 90})
    client.delete(f"/api/v1/alerts/rules/{rule['id']}", headers=admin)
    with db_engine.connect() as c:
        actions = [r[0] for r in c.execute(text("SELECT action FROM audit_log ORDER BY id"))]
    for expected in ("pump_created", "alert_rule_created", "pump_updated", "alert_rule_updated", "alert_rule_deleted"):
        assert expected in actions, expected
