from fastapi import FastAPI

from app.core.config import settings
from app.core.logger import configure_logging
from app.routers import health

configure_logging()

app = FastAPI(title=settings.app_name, version=settings.app_version, debug=settings.debug)

app.include_router(health.router, prefix="/api/v1")
