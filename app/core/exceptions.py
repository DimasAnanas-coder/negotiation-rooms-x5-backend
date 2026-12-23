from enum import StrEnum


class ErrorType(StrEnum):
    BAD_REQUEST = "bad_request"
    UNAUTHORIZED = "unauthorized"
    FORBIDDEN = "forbidden"
    NOT_FOUND = "not_found"
    CONFLICT = "conflict"
    LOCKED = "locked"
    VALIDATION_ERROR = "validation_error"
    INTERNAL_ERROR = "internal_error"


class ApplicationError(Exception):
    def __init__(self, error_type: ErrorType, code: str, message: str):
        super().__init__(message)
        self.error_type = error_type
        self.code = code
        self.message = message


class DataValidationError(ApplicationError):
    def __init__(self, message: str = "Некорректные данные запроса"):
        super().__init__(
            ErrorType.VALIDATION_ERROR,
            "VALIDATION_ERROR",
            message,
        )


class TokenConfigurationError(ApplicationError):
    def __init__(self):
        super().__init__(
            ErrorType.INTERNAL_ERROR,
            "INTERNAL_ERROR",
            "Ошибка конфигурации сервера при работе с токеном доступа",
        )


class InvalidAccessTokenError(ApplicationError):
    def __init__(self):
        super().__init__(
            ErrorType.UNAUTHORIZED,
            "UNAUTHORIZED",
            "Недействительный токен доступа",
        )
