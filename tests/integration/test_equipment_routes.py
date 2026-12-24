from uuid import uuid4

import httpx
import pytest
import pytest_asyncio
from pydantic import SecretStr
from sqlalchemy import delete, update

from app.core.config import settings
from app.core.security import create_access_token, hash_password
from app.infrastructure.database import session_factory
from app.infrastructure.models import Equipment as EquipmentORM
from app.infrastructure.models import Resource as ResourceORM
from app.infrastructure.models import User as UserORM
from app.main import app
from app.services.models import UserRole

from .booking_fixtures import booking_factory

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def client(monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret_key", SecretStr("equipment-route-test-key-over-32-bytes"))
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test/api/v1"
    ) as client:
        yield client


@pytest_asyncio.fixture
async def catalog(client, booking_factory):
    make_booking, resources = booking_factory
    username = f"equipment-admin-{uuid4().hex}"
    name = f"Проектор {uuid4().hex}"
    password = "equipment-test-password"
    async with session_factory.begin() as session:
        admin = UserORM(
            username=username, password_hash=hash_password(password), role=UserRole.ADMIN
        )
        session.add(admin)
        await session.flush()
        admin_id = admin.id

    try:
        login = await client.post("/auth/token", json={"username": username, "password": password})
        assert login.status_code == 200
        admin_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        employee_token = create_access_token(make_booking().user_id)
        employee_headers = {"Authorization": f"Bearer {employee_token}"}
        yield admin_id, admin_headers, employee_headers, resources[0], name
    finally:
        async with session_factory.begin() as session:
            await session.execute(delete(EquipmentORM).where(EquipmentORM.name == name))
            await session.execute(delete(UserORM).where(UserORM.id == admin_id))


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/equipment"),
        ("POST", "/equipment"),
        ("GET", "/equipment/1"),
        ("GET", "/resources/1/equipment"),
        ("POST", "/resources/1/equipment"),
    ],
)
async def test_equipment_routes_require_bearer_token(client, method, path):
    response = await client.request(method, path)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"
    assert response.json()["error"]["code"] == "UNAUTHORIZED"


async def test_catalog_create_read_and_name_conflict(client, catalog):
    _, admin, employee, _, name = catalog
    before = await client.get("/equipment", headers=employee)
    assert before.status_code == 200
    total = before.json()["pagination"]["total"]
    response = await client.post("/equipment", json={"name": f" {name} "}, headers=admin)

    assert response.status_code == 201
    equipment = response.json()
    assert equipment == {"id": equipment["id"], "name": name}
    loaded = await client.get(response.headers["Location"], headers=employee)
    assert loaded.status_code == 200
    assert loaded.json() == equipment

    listing = await client.get(
        "/equipment", params={"limit": 999, "offset": total}, headers=employee
    )
    assert listing.status_code == 200
    assert listing.json() == {
        "data": [equipment],
        "pagination": {"total": total + 1, "limit": 100, "offset": total, "has_more": False},
    }

    duplicate = await client.post("/equipment", json={"name": name}, headers=admin)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EQUIPMENT_NAME_EXISTS"


async def test_assign_and_list_room_equipment(client, catalog):
    _, admin, employee, resource_id, name = catalog
    resource_path = f"/resources/{resource_id}/equipment"
    empty = await client.get(resource_path, headers=employee)
    assert empty.status_code == 200
    assert empty.json() == []

    created = await client.post("/equipment", json={"name": name}, headers=admin)
    assert created.status_code == 201
    equipment = created.json()
    payload = {"equipment_id": equipment["id"]}

    assigned = await client.post(resource_path, json=payload, headers=admin)
    assert assigned.status_code == 204
    assert assigned.content == b""
    duplicated = await client.post(resource_path, json=payload, headers=admin)
    assert duplicated.status_code == 409
    assert duplicated.json()["error"]["code"] == "EQUIPMENT_ALREADY_ASSIGNED"

    listed = await client.get(resource_path, headers=employee)
    assert listed.status_code == 200
    assert listed.json() == [equipment]


async def test_equipment_permissions_use_current_database_role(client, catalog):
    admin_id, admin, employee, resource_id, name = catalog
    response = await client.post("/equipment", json={"name": name}, headers=employee)
    assert response.status_code == 403

    created = await client.post("/equipment", json={"name": name}, headers=admin)
    assert created.status_code == 201
    payload = {"equipment_id": created.json()["id"]}

    forbidden = await client.post(f"/resources/{resource_id}/equipment", json=payload, headers=employee)
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"

    async with session_factory.begin() as session:
        await session.execute(
            update(UserORM).where(UserORM.id == admin_id).values(role=UserRole.EMPLOYEE)
        )

    forbidden = await client.post(f"/resources/{resource_id}/equipment", json=payload, headers=admin)
    assert forbidden.status_code == 403


async def test_equipment_validation_and_not_found(client, catalog):
    _, admin, _, resource_id, _ = catalog
    missing_id = 2**63 - 1
    cases = [
        ("POST", "/equipment", {"name": "  "}, 422, "VALIDATION_ERROR"),
        ("GET", "/equipment?offset=-1", None, 422, "VALIDATION_ERROR"),
        ("POST", f"/resources/{resource_id}/equipment", {"equipment_id": 0}, 422, "VALIDATION_ERROR"),
        ("GET", f"/equipment/{missing_id}", None, 404, "NOT_FOUND"),
        ("GET", f"/resources/{missing_id}/equipment", None, 404, "NOT_FOUND"),
        ("POST", f"/resources/{resource_id}/equipment", {"equipment_id": missing_id}, 404, "NOT_FOUND"),
    ]
    for method, path, body, expected_status, expected_code in cases:
        response = await client.request(method, path, json=body, headers=admin)
        assert response.status_code == expected_status, response.text
        assert response.json()["error"]["code"] == expected_code


async def test_filter_resources_by_equipment_and_activity(client, catalog, booking_factory):
    _, admin, employee, first_room, name = catalog
    _, resources = booking_factory
    second_room = resources[1]
    async with session_factory.begin() as session:
        await session.execute(
            update(ResourceORM).where(ResourceORM.id == second_room).values(is_active=False)
        )

    created = await client.post("/equipment", json={"name": name}, headers=admin)
    assert created.status_code == 201
    equipment_id = created.json()["id"]
    filters = {"equipment_id": equipment_id}

    for room_id in (first_room, second_room):
        response = await client.post(
            f"/resources/{room_id}/equipment", json=filters, headers=admin
        )
        assert response.status_code == 204
        listed = await client.get("/resources", params=filters, headers=employee)
        assert listed.status_code == 200
        assert listed.json()["pagination"]["total"] == (1 if room_id == first_room else 2)

    page = await client.get("/resources", params={**filters, "limit": 1}, headers=employee)
    assert page.status_code == 200
    assert [item["id"] for item in page.json()["data"]] == [first_room]
    assert page.json()["pagination"] == {"total": 2, "limit": 1, "offset": 0, "has_more": True}

    next_page = await client.get(
        "/resources", params={**filters, "limit": 1, "offset": 1}, headers=employee
    )
    assert next_page.status_code == 200
    assert [item["id"] for item in next_page.json()["data"]] == [second_room]
    assert next_page.json()["pagination"]["total"] == 2
    assert next_page.json()["pagination"]["has_more"] is False

    for active, room_id in (("true", first_room), ("false", second_room)):
        listed = await client.get(
            "/resources", params={**filters, "is_active": active}, headers=employee
        )
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()["data"]] == [room_id]
        assert listed.json()["pagination"]["total"] == 1

    missing = await client.get(
        "/resources", params={"equipment_id": 2**63 - 1}, headers=employee
    )
    assert missing.status_code == 200
    assert missing.json() == {
        "data": [],
        "pagination": {"total": 0, "limit": 20, "offset": 0, "has_more": False},
    }
