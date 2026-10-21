from fastapi import APIRouter

router = APIRouter(tags=["c_prediction"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"component": "c_prediction", "status": "ok"}
