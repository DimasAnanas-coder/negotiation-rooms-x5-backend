import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.exceptions import ErrorType
from app.presentation.error_handlers import register_error_handlers
from app.services.exceptions import ServiceError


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

    @app.get("/error")
    async def fail():
        raise ServiceError(error_type, code, message)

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
