from fastapi import APIRouter

router = APIRouter(tags=["auth"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "auth", "status": "ok"}
