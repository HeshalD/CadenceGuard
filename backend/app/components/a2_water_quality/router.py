from fastapi import APIRouter

router = APIRouter(tags=["a2_water_quality"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"component": "a2_water_quality", "status": "ok"}
