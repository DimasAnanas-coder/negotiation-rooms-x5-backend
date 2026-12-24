import asyncio

from app.core.logger import logger
from app.infrastructure.database import session_factory
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.booking import BookingService
from app.services.ports import CalendarPort


async def run_booking_expiration(calendar: CalendarPort, interval_seconds: float) -> None:
    while True:
        try:
            async with session_factory() as session:
                service = BookingService(SqlAlchemyUnitOfWork(session), calendar)
                cancelled_count = await service.cancel_expired_pending()
            if cancelled_count:
                logger.info("Автоматически отменено броней: %s", cancelled_count)
        except Exception:
            logger.exception("Ошибка автоматической отмены просроченных броней")

        await asyncio.sleep(interval_seconds)
