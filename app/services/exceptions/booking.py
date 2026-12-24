from datetime import date

from app.core.exceptions import DataValidationError, ErrorDetailData, ErrorType
from app.services.models.booking import BookingStatus

from .base import ForbiddenError, ServiceError


class BookingNotFoundError(ServiceError):
    def __init__(self, booking_id: int):
        super().__init__(
            ErrorType.NOT_FOUND,
            "NOT_FOUND",
            f"Бронь с ID {booking_id} не найдена",
        )


class BookingAccessForbiddenError(ForbiddenError):
    def __init__(self):
        super().__init__("Операция доступна только владельцу брони")


class InvalidBookingSortError(ServiceError):
    def __init__(self):
        super().__init__(
            ErrorType.BAD_REQUEST,
            "INVALID_REQUEST",
            "Недопустимое значение параметра sort",
        )


class BookingInvalidStateError(ServiceError):
    def __init__(self, current_status: BookingStatus, target_status: BookingStatus):
        super().__init__(
            ErrorType.CONFLICT,
            "INVALID_STATE",
            f"Нельзя изменить статус брони с {current_status.value} на {target_status.value}",
        )


class BookingConfirmationExpiredError(ServiceError):
    def __init__(self):
        super().__init__(
            ErrorType.CONFLICT,
            "INVALID_STATE",
            "Срок подтверждения брони истёк",
        )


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


class BookingValidationError(DataValidationError):
    def __init__(self, field: str, message: str, issue: str = "business_rule"):
        super().__init__(details=[ErrorDetailData(field, issue, message)])


class BookingTimezoneRequiredError(BookingValidationError):
    def __init__(self, field: str):
        super().__init__(field, f"Поле {field} должно содержать часовой пояс", "format")


class BookingResourceIdError(BookingValidationError):
    def __init__(self):
        super().__init__("resource_id", "Некорректный ID переговорной")


class BookingCommentTooLongError(BookingValidationError):
    def __init__(self):
        super().__init__("comment", "Комментарий не может превышать 500 символов", "maximum")


class BookingStartInPastError(BookingValidationError):
    def __init__(self):
        super().__init__("starts_at", "Начало брони должно быть в будущем")


class BookingEndBeforeStartError(BookingValidationError):
    def __init__(self):
        super().__init__("ends_at", "Конец брони должен быть позже начала")


class BookingDurationTooShortError(BookingValidationError):
    def __init__(self):
        super().__init__("ends_at", "Длительность брони должна быть не менее 15 минут")


class BookingDurationTooLongError(BookingValidationError):
    def __init__(self):
        super().__init__("ends_at", "Длительность брони не может превышать 8 часов")


class BookingStartAlignmentError(BookingValidationError):
    def __init__(self):
        super().__init__("starts_at", "Начало брони должно быть кратно 15 минутам")


class NonWorkingDayError(ServiceError):
    def __init__(self, day: date):
        message = f"Дата {day:%d.%m.%Y} является нерабочим днём"
        super().__init__(
            ErrorType.VALIDATION_ERROR,
            "NON_WORKING_DAY",
            "Некорректные данные запроса",
            details=[ErrorDetailData("starts_at", "business_rule", message)],
        )


class BookingLimitReachedError(ServiceError):
    def __init__(self):
        super().__init__(
            ErrorType.CONFLICT,
            "BOOKING_LIMIT_REACHED",
            "У сотрудника уже есть 5 активных броней",
        )
