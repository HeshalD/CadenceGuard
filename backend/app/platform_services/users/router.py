from fastapi import APIRouter

router = APIRouter(tags=["users"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "users", "status": "ok"}
