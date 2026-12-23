from fastapi import APIRouter

from app.core.logger import logger
from app.presentation.schemas.health import HealthResponse


router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    operation_id="healthCheck",
    summary="Проверка живости сервиса",
)
async def health_check() -> HealthResponse:
    logger.debug("Health check requested")
    return HealthResponse(status="ok")
