from contextlib import AbstractAsyncContextManager
from typing import Protocol

from .booking_idempotency_repository import BookingIdempotencyRepositoryPort
from .booking_repository import BookingRepositoryPort
from .resource_repository import ResourceRepositoryPort
from .user_repository import UserRepositoryPort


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
