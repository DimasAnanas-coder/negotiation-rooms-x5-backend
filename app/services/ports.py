from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.services.models import (
    Booking,
    BookingFilters,
    BookingIdempotency,
    BookingSort,
    BookingStatus,
    CreateBookingData,
    CreateUserData,
    Resource,
    User,
)


class UserRepositoryPort(Protocol):
    async def get_by_username(self, username: str) -> User | None:
        ...

    async def get_by_id(self, user_id: int) -> User | None:
        ...

    async def get_by_id_for_update(self, user_id: int) -> User | None:
        ...

    async def create_many_if_absent(
        self, users: Sequence[CreateUserData]
    ) -> Sequence[User]:
        ...


class ResourceRepositoryPort(Protocol):
    async def get_by_id(self, resource_id: int) -> Resource | None:
        ...

    async def create(
        self, name: str, capacity: int, is_active: bool = True
    ) -> Resource:
        ...

    async def list(
        self, limit: int, offset: int, is_active: bool | None = None
    ) -> Sequence[Resource]:
        ...

    async def count(self, is_active: bool | None = None) -> int:
        ...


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
        ...

    async def update_status(
        self, booking_id: int, status: BookingStatus
    ) -> Booking | None:
        ...

    async def cancel_expired_pending(self, cutoff: datetime) -> int:
        ...


class BookingIdempotencyRepositoryPort(Protocol):
    async def get(self, user_id: int, key: UUID) -> BookingIdempotency | None:
        ...

    async def save(
        self, key: UUID, request_hash: str, booking: Booking
    ) -> BookingIdempotency:
        ...


class UnitOfWorkPort(Protocol):
    @property
    def users(self) -> UserRepositoryPort:
        ...

    @property
    def resources(self) -> ResourceRepositoryPort:
        ...

    @property
    def bookings(self) -> BookingRepositoryPort:
        ...

    @property
    def idempotency(self) -> BookingIdempotencyRepositoryPort:
        ...

    def begin(self) -> AbstractAsyncContextManager[object]:
        ...
