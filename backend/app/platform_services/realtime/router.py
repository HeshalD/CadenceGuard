from fastapi import APIRouter

router = APIRouter(tags=["realtime"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"platform": "realtime", "status": "ok"}
