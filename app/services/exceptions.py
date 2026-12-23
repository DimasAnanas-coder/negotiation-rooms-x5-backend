from app.core.exceptions import ApplicationError, ErrorType


class ServiceError(ApplicationError):
    pass


class InvalidCredentialsError(ServiceError):
    def __init__(self):
        super().__init__(
            ErrorType.UNAUTHORIZED,
            "UNAUTHORIZED",
            "Неверный логин или пароль",
        )


class AuthenticationRequiredError(ServiceError):
    def __init__(self):
        super().__init__(
            ErrorType.UNAUTHORIZED,
            "UNAUTHORIZED",
            "Требуется действительный токен доступа",
        )


class ForbiddenError(ServiceError):
    def __init__(self, message: str):
        super().__init__(ErrorType.FORBIDDEN, "FORBIDDEN", message)


class ResourceNotFoundError(ServiceError):
    def __init__(self, resource_id: int):
        super().__init__(
            ErrorType.NOT_FOUND,
            "NOT_FOUND",
            f"Переговорная с ID {resource_id} не найдена",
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
