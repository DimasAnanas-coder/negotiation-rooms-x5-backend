from app.core.exceptions import DataValidationError, ErrorType

from .base import ServiceError


class SlotTakenError(ServiceError):
    def __init__(self):
        super().__init__(ErrorType.CONFLICT, "SLOT_TAKEN", "Это время уже занято")


class IdempotencyMismatchError(ServiceError):
    def __init__(self):
        super().__init__(
            ErrorType.CONFLICT,
            "IDEMPOTENCY_MISMATCH",
            "Ключ идемпотентности уже использован для запроса с другими данными",
        )


class BookingTimezoneRequiredError(DataValidationError):
    def __init__(self, field: str):
        self.field = field
        super().__init__(f"Поле {field} должно содержать часовой пояс")
