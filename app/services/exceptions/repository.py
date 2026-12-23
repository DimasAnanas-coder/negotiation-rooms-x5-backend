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
