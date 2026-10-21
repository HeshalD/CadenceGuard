from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.components.b_fusion import router

app = FastAPI()
app.include_router(router)


def test_health() -> None:
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"component": "b_fusion", "status": "ok"}
