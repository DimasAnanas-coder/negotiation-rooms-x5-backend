from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from app.core.logger import logger


class HealthResponse(BaseModel):
    status: Literal["ok"]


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
