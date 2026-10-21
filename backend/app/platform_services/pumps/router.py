from fastapi import APIRouter

router = APIRouter(tags=["pumps"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "pumps", "status": "ok"}
