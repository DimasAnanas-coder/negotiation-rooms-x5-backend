import logging

from app.core.config import settings

logger = logging.getLogger("app")


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(module)s: %(message)s",
    )
    logger.setLevel(logging.DEBUG if settings.debug else logging.INFO)
