from fastapi import APIRouter

router = APIRouter(tags=["b_fusion"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"component": "b_fusion", "status": "ok"}
