from fastapi import FastAPI

from app.core.config import settings
from app.core.logger import configure_logging
from app.lifespan import lifespan
from app.presentation.handlers import register_handlers

configure_logging()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
)

register_handlers(app)
