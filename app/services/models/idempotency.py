from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from .booking import Booking


@dataclass(frozen=True)
class BookingIdempotency:
    user_id: int
    key: UUID
    request_hash: str
    booking_id: int
    response: Booking
    created_at: datetime
