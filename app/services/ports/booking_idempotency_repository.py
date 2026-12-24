from typing import Protocol
from uuid import UUID

from app.services.models import Booking, BookingIdempotency


class BookingIdempotencyRepositoryPort(Protocol):
    async def get(self, user_id: int, key: UUID) -> BookingIdempotency | None:
        ...

    async def save(
        self, key: UUID, request_hash: str, booking: Booking
    ) -> BookingIdempotency:
        ...
