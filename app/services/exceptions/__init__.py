from .auth import AuthenticationRequiredError, InvalidCredentialsError
from .base import ForbiddenError, ServiceError
from .booking import (
    BookingTimezoneRequiredError,
    IdempotencyMismatchError,
    SlotTakenError,
)
from .repository import (
    BookingPersistenceError,
    IdempotencyPersistenceError,
    RepositoryError,
)
from .resource import ResourceCreationForbiddenError, ResourceNotFoundError
from .validation import InvalidPaginationLimitError, InvalidPaginationOffsetError

__all__ = [
    "AuthenticationRequiredError",
    "BookingPersistenceError",
    "BookingTimezoneRequiredError",
    "ForbiddenError",
    "IdempotencyMismatchError",
    "IdempotencyPersistenceError",
    "InvalidCredentialsError",
    "InvalidPaginationLimitError",
    "InvalidPaginationOffsetError",
    "RepositoryError",
    "ResourceCreationForbiddenError",
    "ResourceNotFoundError",
    "ServiceError",
    "SlotTakenError",
]
