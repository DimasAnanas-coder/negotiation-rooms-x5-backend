from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from app.services.models import (
    Booking,
    BookingFilters,
    BookingSort,
    BookingStatus,
    CreateBookingData,
)


class BookingRepositoryPort(Protocol):
    async def create(
        self, user_id: int, data: CreateBookingData, calendar_data_stale: bool = False
    ) -> Booking:
        ...

    async def get_by_id(self, booking_id: int) -> Booking | None:
        ...

    async def get_by_id_for_update(self, booking_id: int) -> Booking | None:
        ...

    async def list(
        self,
        user_id: int,
        limit: int,
        offset: int,
        filters: BookingFilters = BookingFilters(),
        sort: BookingSort = BookingSort.STARTS_AT,
    ) -> Sequence[Booking]:
        ...

    async def count(self, user_id: int, filters: BookingFilters = BookingFilters()) -> int:
        ...

    async def count_active_by_user(self, user_id: int, now: datetime) -> int:
        ...

    async def has_overlap(
        self, resource_id: int, starts_at: datetime, ends_at: datetime
    ) -> bool:
        ...

    async def list_active_overlapping(
        self, resource_id: int, starts_at: datetime, ends_at: datetime
    ) -> Sequence[Booking]:
        """Возвращает пересекающиеся активные брони по возрастанию времени начала."""
        ...

    async def update_status(
        self, booking_id: int, status: BookingStatus
    ) -> Booking | None:
        ...

    async def cancel_expired_pending(self, cutoff: datetime) -> int:
        ...
