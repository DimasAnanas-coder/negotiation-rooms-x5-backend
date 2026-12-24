from app.core.exceptions import DataValidationError, ErrorDetailData, ErrorType

from .base import ForbiddenError, ServiceError


class EquipmentCreationForbiddenError(ForbiddenError):
    def __init__(self):
        super().__init__("Добавлять оборудование может только администратор")


class EquipmentAssignmentForbiddenError(ForbiddenError):
    def __init__(self):
        super().__init__("Привязывать оборудование к переговорной может только администратор")


class EquipmentNotFoundError(ServiceError):
    def __init__(self, equipment_id: int):
        super().__init__(
            ErrorType.NOT_FOUND,
            "NOT_FOUND",
            f"Оборудование с ID {equipment_id} не найдено",
        )


class InvalidEquipmentNameError(DataValidationError):
    def __init__(self, issue: str, message: str):
        super().__init__(details=[ErrorDetailData("name", issue, message)])


class InvalidEquipmentIdError(DataValidationError):
    def __init__(self):
        super().__init__(
            details=[ErrorDetailData("equipment_id", "business_rule", "Некорректный ID оборудования")]
        )
