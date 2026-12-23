from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mappers.idempotency import to_service, to_snapshot
from app.infrastructure.models import BookingIdempotency as BookingIdempotencyORM
from app.services.exceptions import IdempotencyPersistenceError
from app.services.models import Booking, BookingIdempotency


class BookingIdempotencyRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get(self, user_id: int, key: UUID) -> BookingIdempotency | None:
        record = await self.session.get(BookingIdempotencyORM, (user_id, key))
        return to_service(record) if record is not None else None

    async def save(
        self, key: UUID, request_hash: str, booking: Booking
    ) -> BookingIdempotency:
        record = BookingIdempotencyORM(
            user_id=booking.user_id,
            key=key,
            request_hash=request_hash,
            booking_id=booking.id,
            response=to_snapshot(booking),
        )
        self.session.add(record)
        try:
            await self.session.flush()
        except IntegrityError as error:
            raise IdempotencyPersistenceError() from error
        return to_service(record)
