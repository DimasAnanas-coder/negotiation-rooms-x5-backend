import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorType
from app.presentation.error_handlers import register_error_handlers
from app.services.exceptions import (
    BookingDurationTooLongError,
    BookingPersistenceError,
    BookingTimezoneRequiredError,
    IdempotencyPersistenceError,
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    ResourceCreationForbiddenError,
    ServiceError,
)


@pytest.mark.parametrize(
    "error_type,code,message,status_code",
    [
        (ErrorType.BAD_REQUEST, "INVALID_REQUEST", "Некорректный запрос", 400),
        (ErrorType.UNAUTHORIZED, "UNAUTHORIZED", "Требуется авторизация", 401),
        (ErrorType.FORBIDDEN, "FORBIDDEN", "Недостаточно прав", 403),
        (ErrorType.NOT_FOUND, "NOT_FOUND", "Переговорная не найдена", 404),
        (ErrorType.CONFLICT, "SLOT_TAKEN", "Это время уже занято", 409),
        (ErrorType.CONFLICT, "RESOURCE_INACTIVE", "Переговорная неактивна", 409),
        (ErrorType.LOCKED, "RESOURCE_LOCKED", "Переговорная заблокирована", 423),
        (ErrorType.VALIDATION_ERROR, "MESSAGE_TOO_LONG", "Сообщение слишком длинное", 422),
        (ErrorType.INTERNAL_ERROR, "INTERNAL_ERROR", "Внутренняя ошибка сервера", 500),
    ],
)
def test_error_type_determines_status_and_preserves_error_payload(
    error_type, code, message, status_code
):
    app = FastAPI()
    register_error_handlers(app)
    exception = ServiceError(error_type, code, message)
    assert exception.message == str(exception) == message

    @app.get("/error")
    async def fail():
        raise exception

    with TestClient(app) as client:
        response = client.get("/error")

    assert response.status_code == status_code
    assert response.headers.get("WWW-Authenticate") == (
        "Bearer" if error_type == ErrorType.UNAUTHORIZED else None
    )
    error = response.json()["error"]
    assert error["code"] == code
    assert error["message"] == message
    assert error["details"] == []
    assert error["request_id"]


@pytest.mark.parametrize(
    "exception,status_code",
    [
        (BookingPersistenceError(), 500),
        (IdempotencyPersistenceError(), 500),
        (ResourceCreationForbiddenError(), 403),
        (InvalidPaginationLimitError(), 422),
        (InvalidPaginationOffsetError(), 422),
        (BookingTimezoneRequiredError("starts_at"), 422),
    ],
)
def test_concrete_application_errors_are_mapped(exception, status_code):
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/error")
    async def fail():
        raise exception

    with TestClient(app) as client:
        response = client.get("/error")

    assert response.status_code == status_code
    error = response.json()["error"]
    assert error["code"] == exception.code
    assert error["message"] == exception.message
    assert error["request_id"]


def test_booking_validation_error_contains_field_details():
    app = FastAPI()
    register_error_handlers(app)
    exception = BookingDurationTooLongError()

    @app.get("/error")
    async def fail():
        raise exception

    with TestClient(app) as client:
        response = client.get("/error")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["message"] == "Некорректные данные запроса"
    assert error["details"] == [
        {
            "field": "ends_at",
            "issue": "business_rule",
            "message": "Длительность брони не может превышать 8 часов",
        }
    ]
