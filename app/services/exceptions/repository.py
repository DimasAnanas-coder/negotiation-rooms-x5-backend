from app.core.exceptions import ApplicationError, ErrorType


class RepositoryError(ApplicationError):
    pass


class BookingPersistenceError(RepositoryError):
    def __init__(self):
        super().__init__(
            ErrorType.INTERNAL_ERROR,
            "INTERNAL_ERROR",
            "Не удалось сохранить бронирование",
        )


class IdempotencyPersistenceError(RepositoryError):
    def __init__(self):
        super().__init__(
            ErrorType.INTERNAL_ERROR,
            "INTERNAL_ERROR",
            "Не удалось сохранить результат идемпотентного запроса",
        )


class EquipmentNameConflictError(RepositoryError):
    def __init__(self):
        super().__init__(
            ErrorType.CONFLICT,
            "EQUIPMENT_NAME_EXISTS",
            "Оборудование с таким названием уже существует",
        )


class EquipmentAlreadyAssignedError(RepositoryError):
    def __init__(self):
        super().__init__(
            ErrorType.CONFLICT,
            "EQUIPMENT_ALREADY_ASSIGNED",
            "Оборудование уже привязано к этой переговорной",
        )


class EquipmentPersistenceError(RepositoryError):
    def __init__(self):
        super().__init__(
            ErrorType.INTERNAL_ERROR,
            "INTERNAL_ERROR",
            "Не удалось сохранить данные оборудования",
        )
