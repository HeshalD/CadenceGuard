from fastapi import APIRouter

router = APIRouter(tags=["notifications"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "notifications", "status": "ok"}
