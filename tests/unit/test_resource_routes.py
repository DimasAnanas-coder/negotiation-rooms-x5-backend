from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.core.config import settings
from app.core.security import create_access_token
from app.dependencies.auth import get_user_repository
from app.dependencies.unit_of_work import get_unit_of_work
from app.main import app
from app.services.models import Resource, User, UserRole
from app.services.ports import ResourceRepositoryPort, UnitOfWorkPort, UserRepositoryPort


@pytest.fixture
def resource():
    return Resource(42, "Meeting room", 10, False, datetime(2026, 12, 23, tzinfo=timezone.utc))


@pytest.fixture
def repository():
    return AsyncMock(spec=ResourceRepositoryPort)


@pytest.fixture
def user_repository(monkeypatch):
    monkeypatch.setattr(
        settings, "jwt_secret_key", SecretStr("unit-test-key-for-resource-routes-32-bytes")
    )
    users = {
        1: User(1, "admin", "unused", UserRole.ADMIN),
        2: User(2, "alice", "unused", UserRole.EMPLOYEE),
    }
    repository = AsyncMock(spec=UserRepositoryPort)
    repository.get_by_id.side_effect = users.get
    return repository


@pytest.fixture
def client(repository, user_repository):
    @asynccontextmanager
    async def begin():
        yield

    unit_of_work = Mock(spec=UnitOfWorkPort)
    unit_of_work.resources = repository
    unit_of_work.begin.side_effect = begin
    app.dependency_overrides[get_unit_of_work] = lambda: unit_of_work
    app.dependency_overrides[get_user_repository] = lambda: user_repository
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_unit_of_work, None)
        app.dependency_overrides.pop(get_user_repository, None)


def authorization(user_id):
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.mark.parametrize("method,path", [
    ("GET", "/api/v1/resources"),
    ("GET", "/api/v1/resources/42"),
    ("GET", "/api/v1/resources/42/availability?date=2030-01-01"),
    ("POST", "/api/v1/resources"),
])
def test_resource_routes_require_authentication(client, method, path):
    response = client.request(method, path, json={"name": "Room", "capacity": 10})

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("query", ["", "?date=invalid", "?date=0001-01-01"])
def test_resource_availability_requires_valid_date(client, repository, query):
    response = client.get(
        f"/api/v1/resources/42/availability{query}", headers=authorization(2)
    )

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "date"
    repository.get_by_id.assert_not_awaited()


def test_inactive_resource_availability_response(client, repository, resource):
    repository.get_by_id.return_value = resource
    response = client.get(
        f"/api/v1/resources/{resource.id}/availability",
        params={"date": "2030-01-01"},
        headers=authorization(2),
    )

    assert response.status_code == 200
    assert response.json() == {"resource_id": resource.id, "date": "2030-01-01", "slots": []}


def test_admin_creates_resource_with_location(client, repository, resource, user_repository):
    repository.create.return_value = resource

    response = client.post(
        "/api/v1/resources", headers=authorization(1),
        json={"name": "Meeting room", "capacity": 10, "is_active": False, "id": 999},
    )

    assert response.status_code == 201
    assert response.headers["Location"].endswith("/api/v1/resources/42")
    assert response.json() == {
        "id": 42, "name": "Meeting room", "capacity": 10,
        "is_active": False, "created_at": "2026-12-23T00:00:00Z",
    }
    repository.create.assert_awaited_once_with("Meeting room", 10, False)
    user_repository.get_by_id.assert_awaited_once_with(1)


def test_employee_cannot_create_resource(client, repository):
    response = client.post(
        "/api/v1/resources", headers=authorization(2),
        json={"name": "Room", "capacity": 5},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    repository.create.assert_not_awaited()


@pytest.mark.parametrize("payload,field,issue", [
    ({"capacity": 1}, "name", "required"),
    ({"name": "", "capacity": 1}, "name", "minimum"),
    ({"name": "x" * 121, "capacity": 1}, "name", "maximum"),
    ({"name": "Room", "capacity": 0}, "capacity", "minimum"),
    ({"name": "Room", "capacity": 501}, "capacity", "maximum"),
])
def test_resource_create_validates_payload(client, repository, payload, field, issue):
    response = client.post("/api/v1/resources", headers=authorization(1), json=payload)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert any(detail["field"] == field and detail["issue"] == issue for detail in error["details"])
    repository.create.assert_not_awaited()


def test_employee_can_get_resource(client, repository, resource):
    repository.get_by_id.return_value = resource

    response = client.get("/api/v1/resources/42", headers=authorization(2))

    assert response.status_code == 200
    assert response.json()["id"] == 42
    assert response.json()["is_active"] is False
    repository.get_by_id.assert_awaited_once_with(42)


def test_resource_not_found(client, repository):
    repository.get_by_id.return_value = None

    response = client.get("/api/v1/resources/42", headers=authorization(2))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_list_resources_filters_and_caps_limit(client, repository, resource):
    repository.count.return_value = 120
    repository.list.return_value = [resource]

    response = client.get(
        "/api/v1/resources", headers=authorization(2),
        params={"limit": 1000, "offset": 5, "is_active": "false", "equipment_id": 7},
    )

    assert response.status_code == 200
    assert response.json()["pagination"] == {
        "total": 120, "limit": 100, "offset": 5, "has_more": True,
    }
    assert response.json()["data"][0]["id"] == 42
    repository.count.assert_awaited_once_with(False, equipment_id=7)
    repository.list.assert_awaited_once_with(100, 5, False, equipment_id=7)


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"offset": -1},
        {"is_active": "unknown"},
        {"equipment_id": 0},
        {"equipment_id": 2**63},
        {"equipment_id": "projector"},
    ],
)
def test_list_resources_rejects_invalid_query(client, repository, params):
    response = client.get("/api/v1/resources", headers=authorization(2), params=params)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    repository.list.assert_not_awaited()


def test_empty_page_with_large_offset(client, repository):
    repository.count.return_value = 2
    offset = 10**30

    response = client.get("/api/v1/resources", headers=authorization(2), params={"offset": offset})

    assert response.status_code == 200
    assert response.json() == {
        "data": [],
        "pagination": {"total": 2, "limit": 20, "offset": offset, "has_more": False},
    }
    repository.list.assert_not_awaited()


def test_resource_openapi_contract(client):
    paths = client.get("/openapi.json").json()["paths"]
    collection = paths["/api/v1/resources"]
    item = paths["/api/v1/resources/{resource_id}"]["get"]
    for operation in (collection["get"], collection["post"], item):
        assert operation["security"] == [{"bearerAuth": []}]
    assert collection["get"]["operationId"] == "listResources"
    assert collection["post"]["operationId"] == "createResource"
    assert item["operationId"] == "getResource"
    assert "Location" in collection["post"]["responses"]["201"]["headers"]
