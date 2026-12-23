from .auth import AuthenticationRequiredError, InvalidCredentialsError
from .base import ForbiddenError, ServiceError
from .booking import (
    BookingCommentTooLongError,
    BookingDurationTooLongError,
    BookingDurationTooShortError,
    BookingEndBeforeStartError,
    BookingLimitReachedError,
    BookingResourceIdError,
    BookingStartAlignmentError,
    BookingStartInPastError,
    BookingTimezoneRequiredError,
    IdempotencyMismatchError,
    NonWorkingDayError,
    SlotTakenError,
)
from .repository import (
    BookingPersistenceError,
    IdempotencyPersistenceError,
    RepositoryError,
)
from .resource import (
    ResourceCreationForbiddenError,
    ResourceInactiveError,
    ResourceNotFoundError,
)
from .validation import InvalidPaginationLimitError, InvalidPaginationOffsetError

__all__ = [
    "AuthenticationRequiredError",
    "BookingCommentTooLongError",
    "BookingDurationTooLongError",
    "BookingDurationTooShortError",
    "BookingEndBeforeStartError",
    "BookingLimitReachedError",
    "BookingPersistenceError",
    "BookingResourceIdError",
    "BookingStartAlignmentError",
    "BookingStartInPastError",
    "BookingTimezoneRequiredError",
    "ForbiddenError",
    "IdempotencyMismatchError",
    "IdempotencyPersistenceError",
    "InvalidCredentialsError",
    "InvalidPaginationLimitError",
    "InvalidPaginationOffsetError",
    "NonWorkingDayError",
    "RepositoryError",
    "ResourceCreationForbiddenError",
    "ResourceInactiveError",
    "ResourceNotFoundError",
    "ServiceError",
    "SlotTakenError",
]
