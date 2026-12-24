from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from unittest.mock import AsyncMock

import pytest

from app.core.exceptions import DataValidationError, ErrorType
from app.services.exceptions import (
    ForbiddenError,
    InvalidAvailabilityDateError,
    InvalidEquipmentIdError,
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    ResourceCreationForbiddenError,
    ResourceNotFoundError,
)
from app.services.models import (
    AvailabilitySlot,
    Booking,
    BookingStatus,
    CreateResourceData,
    Resource,
    ResourceAvailability,
    User,
    UserRole,
)
from app.services.ports import (
    BookingIdempotencyRepositoryPort,
    BookingRepositoryPort,
    ResourceRepositoryPort,
    UserRepositoryPort,
)
from app.services.resource import ResourceService

pytestmark = pytest.mark.asyncio
DAY = date(2030, 1, 1)
DAY_START = datetime(2029, 12, 31, 21, tzinfo=timezone.utc)
DAY_END = DAY_START + timedelta(days=1)


class FakeUnitOfWork:
    def __init__(self):
        self.users = AsyncMock(spec=UserRepositoryPort)
        self.bookings = AsyncMock(spec=BookingRepositoryPort)
        self.idempotency = AsyncMock(spec=BookingIdempotencyRepositoryPort)
        self._resources = AsyncMock(spec=ResourceRepositoryPort)
        self.commits = 0
        self.rollbacks = 0

    @property
    def resources(self):
        return self._resources

    @asynccontextmanager
    async def begin(self):
        try:
            yield
        except BaseException:
            self.rollbacks += 1
            raise
        else:
            self.commits += 1


@pytest.fixture
def unit_of_work():
    return FakeUnitOfWork()


@pytest.fixture
def service(unit_of_work):
    return ResourceService(unit_of_work)


@pytest.fixture
def resource():
    return Resource(
        id=42,
        name="Room",
        capacity=10,
        is_active=True,
        created_at=datetime(2026, 12, 21, tzinfo=timezone.utc),
    )


@pytest.fixture
def admin():
    return User(id=1, username="admin", password_hash="unused", role=UserRole.ADMIN)


@pytest.fixture
def employee():
    return User(id=2, username="alice", password_hash="unused", role=UserRole.EMPLOYEE)


@pytest.mark.parametrize(
    "occupied_hours,free_hours",
    [
        ([], [(0, 24)]),
        ([(10, 11), (11, 12)], [(0, 10), (12, 24)]),
        ([(-2, 1), (23, 26)], [(1, 23)]),
        ([(hour, hour + 8) for hour in (0, 8, 16)], []),
    ],
)
async def test_resource_availability(service, unit_of_work, resource, occupied_hours, free_hours):
    unit_of_work.resources.get_by_id.return_value = resource
    unit_of_work.bookings.list_active_overlapping.return_value = [
        Booking(
            id=index,
            resource_id=resource.id,
            user_id=1,
            starts_at=DAY_START + timedelta(hours=start),
            ends_at=DAY_START + timedelta(hours=end),
            status=BookingStatus.PENDING,
            comment=None,
            created_at=resource.created_at,
        )
        for index, (start, end) in enumerate(occupied_hours, 1)
    ]

    result = await service.get_availability(resource.id, DAY)

    assert result == ResourceAvailability(
        resource.id,
        DAY,
        tuple(
            AvailabilitySlot(DAY_START + timedelta(hours=start), DAY_START + timedelta(hours=end))
            for start, end in free_hours
        ),
    )
    unit_of_work.bookings.list_active_overlapping.assert_awaited_once_with(
        resource.id, DAY_START, DAY_END
    )
    assert unit_of_work.commits == 1


async def test_inactive_resource_has_no_available_slots(service, unit_of_work, resource):
    unit_of_work.resources.get_by_id.return_value = replace(resource, is_active=False)

    assert await service.get_availability(resource.id, DAY) == ResourceAvailability(
        resource.id, DAY, ()
    )
    unit_of_work.bookings.list_active_overlapping.assert_not_awaited()


async def test_availability_of_missing_resource(service, unit_of_work):
    unit_of_work.resources.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await service.get_availability(42, DAY)
    unit_of_work.bookings.list_active_overlapping.assert_not_awaited()


async def test_availability_rejects_date_before_convertible_utc_boundary(service, unit_of_work):
    with pytest.raises(InvalidAvailabilityDateError) as error:
        await service.get_availability(42, date.min)

    assert error.value.details[0].field == "date"
    unit_of_work.resources.get_by_id.assert_not_awaited()


@pytest.mark.parametrize("is_active", [True, False])
async def test_admin_can_create_resource(
    service, unit_of_work, resource, is_active, admin
):
    resource = replace(resource, is_active=is_active)
    unit_of_work.resources.create.return_value = resource

    result = await service.create(admin, CreateResourceData("Room", 10, is_active))

    assert result is resource
    unit_of_work.resources.create.assert_awaited_once_with("Room", 10, is_active)
    assert unit_of_work.commits == 1
    assert unit_of_work.rollbacks == 0


async def test_employee_cannot_create_resource(service, unit_of_work, employee):
    with pytest.raises(ResourceCreationForbiddenError) as error:
        await service.create(employee, CreateResourceData("Room", 10))

    assert isinstance(error.value, ForbiddenError)
    assert error.value.error_type == ErrorType.FORBIDDEN
    assert error.value.code == "FORBIDDEN"
    unit_of_work.resources.create.assert_not_awaited()
    assert unit_of_work.commits == 0
    assert unit_of_work.rollbacks == 0


async def test_create_rolls_back_if_repository_fails(service, unit_of_work, admin):
    unit_of_work.resources.create.side_effect = RuntimeError("write failed")

    with pytest.raises(RuntimeError, match="write failed"):
        await service.create(admin, CreateResourceData("Room", 10))

    assert unit_of_work.commits == 0
    assert unit_of_work.rollbacks == 1


async def test_get_existing_resource(service, unit_of_work, resource):
    unit_of_work.resources.get_by_id.return_value = resource

    assert await service.get_by_id(resource.id) is resource
    unit_of_work.resources.get_by_id.assert_awaited_once_with(resource.id)


async def test_get_missing_resource(service, unit_of_work):
    unit_of_work.resources.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError) as error:
        await service.get_by_id(42)

    assert error.value.error_type == ErrorType.NOT_FOUND
    assert error.value.code == "NOT_FOUND"
    assert unit_of_work.rollbacks == 1


@pytest.mark.parametrize("is_active", [None, True, False])
@pytest.mark.parametrize("equipment_id", [None, 7])
async def test_list_filters_and_counts_resources(
    service, unit_of_work, resource, is_active, equipment_id
):
    unit_of_work.resources.list.return_value = [resource]
    unit_of_work.resources.count.return_value = 5

    page = await service.list(limit=1, offset=2, is_active=is_active, equipment_id=equipment_id)

    assert page.data == [resource]
    assert page.total == 5
    assert page.limit == 1
    assert page.offset == 2
    assert page.has_more
    unit_of_work.resources.list.assert_awaited_once_with(1, 2, is_active, equipment_id=equipment_id)
    unit_of_work.resources.count.assert_awaited_once_with(is_active, equipment_id=equipment_id)


async def test_list_caps_limit(service, unit_of_work, resource):
    unit_of_work.resources.list.return_value = [resource]
    unit_of_work.resources.count.return_value = 1

    page = await service.list(limit=500)

    assert page.limit == 100
    assert page.data == [resource]
    assert not page.has_more
    unit_of_work.resources.list.assert_awaited_once_with(100, 0, None, equipment_id=None)


@pytest.mark.parametrize("equipment_id", [0, -1, 2**63])
async def test_list_rejects_invalid_equipment_id(service, unit_of_work, equipment_id):
    with pytest.raises(InvalidEquipmentIdError) as error:
        await service.list(equipment_id=equipment_id)

    assert error.value.details[0].field == "equipment_id"
    unit_of_work.resources.count.assert_not_awaited()


@pytest.mark.parametrize(
    "limit,offset,exception_type,field",
    [
        (0, 0, InvalidPaginationLimitError, "limit"),
        (1, -1, InvalidPaginationOffsetError, "offset"),
    ],
)
async def test_list_rejects_invalid_pagination(
    service, unit_of_work, limit, offset, exception_type, field
):
    with pytest.raises(exception_type) as error:
        await service.list(limit, offset)

    assert isinstance(error.value, DataValidationError)
    assert error.value.code == "VALIDATION_ERROR"
    assert error.value.message == "Некорректные данные запроса"
    assert error.value.details[0].field == field
    assert error.value.details[0].issue == "minimum"
    unit_of_work.resources.list.assert_not_awaited()
    unit_of_work.resources.count.assert_not_awaited()


async def test_list_last_page(service, unit_of_work, resource):
    unit_of_work.resources.list.return_value = [resource]
    unit_of_work.resources.count.return_value = 5

    page = await service.list(limit=2, offset=4)

    assert page.data == [resource]
    assert not page.has_more


async def test_list_default_pagination_and_empty_page(service, unit_of_work):
    unit_of_work.resources.list.return_value = []
    unit_of_work.resources.count.return_value = 0

    page = await service.list()

    assert page.data == []
    assert page.total == 0
    assert page.limit == 20
    assert page.offset == 0
    assert not page.has_more
    unit_of_work.resources.list.assert_not_awaited()


async def test_list_offset_beyond_total_returns_empty_page(service, unit_of_work):
    unit_of_work.resources.count.return_value = 5

    page = await service.list(offset=10**30)

    assert page.data == []
    assert page.total == 5
    assert page.offset == 10**30
    assert not page.has_more
    unit_of_work.resources.list.assert_not_awaited()
