from fastapi import FastAPI

from .error_handlers import register_error_handlers
from .routers import auth, booking, equipment, health, resource

ROUTERS = (
    auth.router,
    health.router,
    resource.router,
    booking.router,
    equipment.router,
)


def register_handlers(app: FastAPI) -> None:
    register_error_handlers(app)
    for router in ROUTERS:
        app.include_router(router, prefix="/api/v1")
