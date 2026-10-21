from fastapi import APIRouter

router = APIRouter(tags=["alerts"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "alerts", "status": "ok"}
