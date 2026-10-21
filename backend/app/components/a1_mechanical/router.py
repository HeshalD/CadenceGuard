from fastapi import APIRouter

router = APIRouter(tags=["a1_mechanical"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"component": "a1_mechanical", "status": "ok"}
