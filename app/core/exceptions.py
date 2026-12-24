from collections.abc import Sequence
from dataclasses import dataclass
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


@dataclass(frozen=True)
class ErrorDetailData:
    field: str
    issue: str
    message: str


class ApplicationError(Exception):
    def __init__(
        self,
        error_type: ErrorType,
        code: str,
        message: str,
        details: Sequence[ErrorDetailData] = (),
    ):
        super().__init__(message)
        self.error_type = error_type
        self.code = code
        self.details = tuple(details)

    @property
    def message(self) -> str:
        return self.args[0]


class DataValidationError(ApplicationError):
    def __init__(
        self,
        message: str = "Некорректные данные запроса",
        details: Sequence[ErrorDetailData] = (),
    ):
        super().__init__(
            ErrorType.VALIDATION_ERROR,
            "VALIDATION_ERROR",
            message,
            details,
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
