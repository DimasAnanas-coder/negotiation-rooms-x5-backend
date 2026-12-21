import jwt
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import settings
from app.core.security import hash_password
from app.dependencies.auth import get_user_repository
from app.main import app
from app.models import User, UserRole
from app.ports import UserRepositoryPort


class FakeUserRepository(UserRepositoryPort):
    def __init__(self, user: User):
        self.user = user

    async def get_by_username(self, username: str) -> User | None:
        return self.user if self.user.username == username else None


@pytest.fixture
def auth_client(monkeypatch):
    monkeypatch.setattr(
        settings,
        "jwt_secret_key",
        SecretStr("unit-test-signing-key-with-at-least-32-bytes"),
    )
    monkeypatch.setattr(settings, "jwt_access_token_expire_minutes", 30)

    user = User(
        id=42,
        username="alice",
        password_hash=hash_password("test-password"),
        role=UserRole.EMPLOYEE,
    )
    app.dependency_overrides[get_user_repository] = lambda: FakeUserRepository(user)

    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_user_repository, None)


def test_valid_credentials_return_signed_token(auth_client):
    response = auth_client.post(
        "/api/v1/auth/token",
        json={"username": "alice", "password": "test-password"},
    )

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"access_token", "token_type"}
    assert body["token_type"] == "bearer"

    claims = jwt.decode(
        body["access_token"],
        settings.jwt_secret_key.get_secret_value(),
        algorithms=["HS256"],
        options={"require": ["sub", "iat", "exp"]},
    )
    assert claims["sub"] == "42"
    assert claims["exp"] - claims["iat"] == 30 * 60


@pytest.mark.parametrize(
    "username,password",
    [("alice", "wrong-password"), ("unknown-user", "test-password")],
)
def test_invalid_credentials_return_401(auth_client, username, password):
    response = auth_client.post(
        "/api/v1/auth/token",
        json={"username": username, "password": password},
    )

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    error = response.json()["error"]
    assert error["code"] == "UNAUTHORIZED"
    assert error["message"] == "Неверный логин или пароль"
    assert error["details"] == []
    assert error["request_id"]


@pytest.mark.parametrize(
    "payload,field,issue",
    [
        ({"username": "alice"}, "password", "required"),
        ({"username": "", "password": "test-password"}, "username", "minimum"),
        ({"username": "alice", "password": ""}, "password", "minimum"),
        ({"username": "alice", "password": "x" * 129}, "password", "maximum"),
    ],
)
def test_invalid_request_returns_error_response(auth_client, payload, field, issue):
    response = auth_client.post("/api/v1/auth/token", json=payload)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["request_id"]
    assert any(
        detail["field"] == field and detail["issue"] == issue
        for detail in error["details"]
    )


def test_missing_signing_key_prevents_token_issuance(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret_key", SecretStr(""))

    response = auth_client.post(
        "/api/v1/auth/token",
        json={"username": "alice", "password": "test-password"},
    )

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "JWT_SECRET_KEY" not in response.text
