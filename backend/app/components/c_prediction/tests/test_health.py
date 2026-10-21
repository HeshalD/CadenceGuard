from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.components.c_prediction import router

app = FastAPI()
app.include_router(router)


def test_health() -> None:
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"component": "c_prediction", "status": "ok"}
