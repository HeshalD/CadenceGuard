from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

COMPONENTS = ["a1_mechanical", "a2_water_quality", "b_fusion", "c_prediction"]
PLATFORM = ["auth", "users", "pumps", "alerts", "notifications", "realtime"]


def test_root_health() -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_all_routers_registered() -> None:
    for name in COMPONENTS:
        r = client.get(f"/api/v1/{name}/health")
        assert r.status_code == 200
        assert r.json() == {"component": name, "status": "ok"}
    for name in PLATFORM:
        assert client.get(f"/api/v1/{name}/health").status_code == 200
