from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.exceptions import (
    ApplicationError,
    DataValidationError,
    ErrorDetailData,
    ErrorType,
)
from app.core.logger import logger
from app.presentation.schemas.errors import Error, ErrorDetail, ErrorResponse

ERROR_STATUS_MAP = {
    ErrorType.BAD_REQUEST: status.HTTP_400_BAD_REQUEST,
    ErrorType.UNAUTHORIZED: status.HTTP_401_UNAUTHORIZED,
    ErrorType.FORBIDDEN: status.HTTP_403_FORBIDDEN,
    ErrorType.NOT_FOUND: status.HTTP_404_NOT_FOUND,
    ErrorType.CONFLICT: status.HTTP_409_CONFLICT,
    ErrorType.LOCKED: status.HTTP_423_LOCKED,
    ErrorType.VALIDATION_ERROR: status.HTTP_422_UNPROCESSABLE_CONTENT,
    ErrorType.INTERNAL_ERROR: status.HTTP_500_INTERNAL_SERVER_ERROR,
}

validation_issues = {
    "missing": "required",
    "string_too_short": "minimum",
    "string_too_long": "maximum",
    "too_short": "minimum",
    "too_long": "maximum",
    "greater_than_equal": "minimum",
    "less_than_equal": "maximum",
    "string_type": "format",
    "int_parsing": "format",
    "int_type": "format",
    "bool_parsing": "format",
    "bool_type": "format",
    "json_invalid": "format",
}


def error_response(exception: ApplicationError) -> JSONResponse:
    status_code = ERROR_STATUS_MAP[exception.error_type]
    headers = (
        {"WWW-Authenticate": "Bearer"}
        if exception.error_type == ErrorType.UNAUTHORIZED
        else None
    )
    response = ErrorResponse(
        error=Error(
            code=exception.code,
            message=exception.message,
            details=[
                ErrorDetail(field=detail.field, issue=detail.issue, message=detail.message)
                for detail in exception.details
            ],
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
        ErrorDetailData(
            field=validation_field(error["loc"]),
            issue=validation_issues.get(error["type"], error["type"]),
            message=error["msg"],
        )
        for error in exception.errors()
    ]
    return error_response(DataValidationError(details=details))


async def application_error_handler(
    request: Request, exception: ApplicationError
) -> JSONResponse:
    if exception.error_type == ErrorType.INTERNAL_ERROR:
        logger.error("%s: %s", type(exception).__name__, exception)

    return error_response(exception)


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(ApplicationError, application_error_handler)
