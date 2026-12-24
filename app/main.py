from fastapi import FastAPI

from app.core.config import settings
from app.core.logger import configure_logging
from app.lifespan import lifespan
from app.presentation.error_handlers import register_error_handlers
from app.presentation.routers import auth, booking, health, resource

configure_logging()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
)

register_error_handlers(app)
app.include_router(auth.router, prefix="/api/v1")
app.include_router(health.router, prefix="/api/v1")
app.include_router(resource.router, prefix="/api/v1")
app.include_router(booking.router, prefix="/api/v1")
