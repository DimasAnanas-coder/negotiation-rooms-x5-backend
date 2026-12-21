from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import ApplicationError
from app.core.logger import logger
from app.schemas.errors import Error, ErrorDetail, ErrorResponse
from app.services.exceptions import AuthenticationRequiredError, InvalidCredentialsError

APPLICATION_ERROR_MAP = {
    InvalidCredentialsError: (
        status.HTTP_401_UNAUTHORIZED,
        "UNAUTHORIZED",
        "Неверный логин или пароль",
    ),
    AuthenticationRequiredError: (
        status.HTTP_401_UNAUTHORIZED,
        "UNAUTHORIZED",
        "Требуется действительный токен доступа",
    ),
}

INTERNAL_ERROR_RESPONSE = (
    status.HTTP_500_INTERNAL_SERVER_ERROR,
    "INTERNAL_ERROR",
    "Внутренняя ошибка сервера",
)

validation_issues = {
    "missing": "required",
    "string_too_short": "minimum",
    "string_too_long": "maximum",
    "too_short": "minimum",
    "too_long": "maximum",
    "string_type": "format",
    "json_invalid": "format",
}


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: list[ErrorDetail] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    response = ErrorResponse(
        error=Error(
            code=code,
            message=message,
            details=details if details is not None else [],
            request_id=f"req_{uuid4().hex}",
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=response.model_dump(mode="json"),
        headers=headers,
    )


def validation_field(location: tuple[str | int, ...]) -> str:
    field = ""
    for item in location[1:]:
        if isinstance(item, int):
            field += f"[{item}]"
        else:
            field = f"{field}.{item}" if field else item
    return field


async def validation_error_handler(
    request: Request, exception: RequestValidationError
) -> JSONResponse:
    details = [
        ErrorDetail(
            field=validation_field(error["loc"]),
            issue=validation_issues.get(error["type"], error["type"]),
            message=error["msg"],
        )
        for error in exception.errors()
    ]
    return error_response(
        422,
        "VALIDATION_ERROR",
        "Некорректные данные запроса",
        details=details,
    )


async def application_error_handler(
    request: Request, exception: ApplicationError
) -> JSONResponse:
    status_code, code, message = APPLICATION_ERROR_MAP.get(
        type(exception), INTERNAL_ERROR_RESPONSE
    )
    if status_code >= 500:
        logger.error("%s: %s", type(exception).__name__, exception)

    headers = {"WWW-Authenticate": "Bearer"} if status_code == 401 else None
    return error_response(
        status_code,
        code,
        message,
        headers=headers,
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(ApplicationError, application_error_handler)
