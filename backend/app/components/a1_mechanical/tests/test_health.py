from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.components.a1_mechanical import router

app = FastAPI()
app.include_router(router)


def test_health() -> None:
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"component": "a1_mechanical", "status": "ok"}
