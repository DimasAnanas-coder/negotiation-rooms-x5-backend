from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class BookingStatus(StrEnum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"


class BookingSort(StrEnum):
    STARTS_AT = "starts_at"
    STARTS_AT_DESC = "-starts_at"
    CREATED_AT = "created_at"
    CREATED_AT_DESC = "-created_at"


@dataclass(frozen=True)
class Booking:
    id: int
    resource_id: int
    user_id: int
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    comment: str | None
    created_at: datetime
    calendar_data_stale: bool = False


@dataclass(frozen=True)
class CreateBookingData:
    resource_id: int
    starts_at: datetime
    ends_at: datetime
    comment: str | None = None


@dataclass(frozen=True)
class BookingFilters:
    resource_id: int | None = None
    status: BookingStatus | None = None
    starts_from: datetime | None = None
    starts_to: datetime | None = None
