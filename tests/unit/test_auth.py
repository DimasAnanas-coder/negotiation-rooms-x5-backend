from collections.abc import Sequence
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.dependencies.auth import get_current_user, get_user_repository
from app.main import app
from app.presentation.error_handlers import register_error_handlers
from app.services.models import CreateUserData, User, UserRole


class FakeUserRepository:
    def __init__(self, user: User):
        self.user = user

    async def get_by_username(self, username: str) -> User | None:
        return self.user if self.user.username == username else None

    async def get_by_id(self, user_id: int) -> User | None:
        return self.user if self.user.id == user_id else None

    async def get_by_id_for_update(self, user_id: int) -> User | None:
        return await self.get_by_id(user_id)

    async def create_many_if_absent(
        self, users: Sequence[CreateUserData]
    ) -> Sequence[User]:
        raise NotImplementedError


@pytest.fixture
def fake_repository(monkeypatch):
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
    return FakeUserRepository(user)


@pytest.fixture
def auth_client(fake_repository):
    app.dependency_overrides[get_user_repository] = lambda: fake_repository

    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_user_repository, None)


@pytest.fixture
def protected_client(fake_repository):
    test_app = FastAPI()
    register_error_handlers(test_app)
    test_app.dependency_overrides[get_user_repository] = lambda: fake_repository

    @test_app.get("/protected")
    async def protected(current_user: Annotated[User, Depends(get_current_user)]):
        return {
            "id": current_user.id,
            "username": current_user.username,
            "role": current_user.role.value,
        }

    with TestClient(test_app) as client:
        yield client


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


def test_current_user_with_valid_bearer_token(protected_client):
    token = create_access_token(42)
    response = protected_client.get(
        "/protected", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    assert response.json() == {"id": 42, "username": "alice", "role": "employee"}


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Basic credentials"},
        {"Authorization": "Bearer"},
        {"Authorization": "Bearer invalid-token"},
    ],
)
def test_current_user_requires_valid_bearer_token(protected_client, headers):
    response = protected_client.get("/protected", headers=headers)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_token_for_unknown_user_is_rejected(protected_client):
    token = create_access_token(99)
    response = protected_client.get(
        "/protected", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_expired_token_is_rejected_by_dependency(protected_client):
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {"sub": "42", "iat": now - timedelta(minutes=2), "exp": now - timedelta(minutes=1)},
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    response = protected_client.get(
        "/protected", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


def test_protected_route_uses_bearer_scheme(protected_client):
    schema = protected_client.get("/openapi.json").json()

    assert schema["components"]["securitySchemes"]["bearerAuth"] == {
        "type": "http",
        "scheme": "bearer",
    }
    assert schema["paths"]["/protected"]["get"]["security"] == [{"bearerAuth": []}]
