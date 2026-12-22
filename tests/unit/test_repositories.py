from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.models import Resource as ResourceORM
from app.infrastructure.models import User as UserORM
from app.infrastructure.repositories.resource import ResourceRepository
from app.infrastructure.repositories.user import UserRepository
from app.services.models import Resource, User, UserRole

pytestmark = pytest.mark.asyncio


@pytest.fixture
def session():
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def orm_user():
    return UserORM(
        id=42,
        username="alice",
        password_hash="test-hash",
        role=UserRole.EMPLOYEE,
    )


@pytest.fixture
def orm_resource():
    return ResourceORM(
        id=10,
        name="Room",
        capacity=5,
        is_active=True,
        created_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
    )


@pytest.mark.parametrize(
    "method,argument", [("get_by_username", "alice"), ("get_by_id", 42)]
)
async def test_user_repository_returns_service_model(
    session, orm_user, method, argument
):
    session.get.return_value = orm_user
    session.scalar.return_value = orm_user

    user = await getattr(UserRepository(session), method)(argument)

    assert type(user) is User
    assert user == User(
        id=42,
        username="alice",
        password_hash="test-hash",
        role=UserRole.EMPLOYEE,
    )


async def test_user_repository_returns_none_for_missing_user(session):
    session.get.return_value = None
    session.scalar.return_value = None
    repository = UserRepository(session)

    assert await repository.get_by_id(42) is None
    assert await repository.get_by_username("missing") is None


async def test_resource_repository_get_returns_service_model(session, orm_resource):
    session.get.return_value = orm_resource

    resource = await ResourceRepository(session).get_by_id(10)

    assert type(resource) is Resource
    assert resource == Resource(
        id=10,
        name="Room",
        capacity=5,
        is_active=True,
        created_at=orm_resource.created_at,
    )
    session.get.assert_awaited_once_with(ResourceORM, 10)


async def test_resource_repository_returns_none_for_missing_resource(session):
    session.get.return_value = None

    assert await ResourceRepository(session).get_by_id(10) is None


async def test_resource_repository_create_maps_generated_fields_after_flush(session):
    created_at = datetime(2026, 12, 21, tzinfo=timezone.utc)

    async def flush():
        model = session.add.call_args.args[0]
        model.id = 42
        model.created_at = created_at

    session.flush.side_effect = flush

    resource = await ResourceRepository(session).create("Room", 5, False)

    assert type(session.add.call_args.args[0]) is ResourceORM
    assert type(resource) is Resource
    assert resource == Resource(
        id=42, name="Room", capacity=5, is_active=False, created_at=created_at
    )
    session.flush.assert_awaited_once()
    session.commit.assert_not_awaited()


async def test_resource_repository_list_maps_every_resource(session, orm_resource):
    second = ResourceORM(
        id=11,
        name="Other room",
        capacity=8,
        is_active=False,
        created_at=orm_resource.created_at,
    )
    session.scalars.return_value = Mock()
    session.scalars.return_value.all.return_value = [orm_resource, second]

    resources = await ResourceRepository(session).list(20, 0)

    assert list(resources) == [
        Resource(10, "Room", 5, True, orm_resource.created_at),
        Resource(11, "Other room", 8, False, orm_resource.created_at),
    ]
    assert all(type(resource) is Resource for resource in resources)


async def test_resource_repository_lists_empty_result(session):
    session.scalars.return_value = Mock()
    session.scalars.return_value.all.return_value = []

    assert await ResourceRepository(session).list(20, 0) == []
