from app.core.exceptions import ErrorType

from .base import ServiceError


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
