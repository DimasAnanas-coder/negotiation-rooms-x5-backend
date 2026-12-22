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
