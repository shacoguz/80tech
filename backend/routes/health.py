"""GET /api/health - liveness check (does not call external APIs)."""

from fastapi import APIRouter

from config import settings
from schemas import HealthResponse, Meta

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Backend liveness check")
async def health() -> HealthResponse:
    return HealthResponse(
        meta=Meta(source="EcoTwin Backend", is_mock=False, is_simulated=False),
        status="ok",
        service="ecotwin-backend",
        version=settings.app_version,
    )
