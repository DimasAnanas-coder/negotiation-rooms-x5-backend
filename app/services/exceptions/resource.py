from app.core.exceptions import DataValidationError, ErrorDetailData, ErrorType

from .base import ForbiddenError, ServiceError


class ResourceCreationForbiddenError(ForbiddenError):
    def __init__(self):
        super().__init__("Создавать переговорные может только администратор")


class ResourceNotFoundError(ServiceError):
    def __init__(self, resource_id: int):
        super().__init__(
            ErrorType.NOT_FOUND,
            "NOT_FOUND",
            f"Переговорная с ID {resource_id} не найдена",
        )


class ResourceInactiveError(ServiceError):
    def __init__(self):
        super().__init__(
            ErrorType.CONFLICT,
            "RESOURCE_INACTIVE",
            "Переговорная неактивна",
        )


class InvalidAvailabilityDateError(DataValidationError):
    def __init__(self):
        super().__init__(
            details=[ErrorDetailData("date", "business_rule", "Дата вне допустимого диапазона")]
        )
