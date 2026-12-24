from contextlib import asynccontextmanager
from datetime import datetime, timezone
from unittest.mock import AsyncMock, Mock

import pytest

from app.services.equipment import EquipmentService
from app.services.exceptions import (
    EquipmentAlreadyAssignedError,
    EquipmentAssignmentForbiddenError,
    EquipmentCreationForbiddenError,
    EquipmentNameConflictError,
    EquipmentNotFoundError,
    InvalidEquipmentNameError,
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    ResourceNotFoundError,
)
from app.services.models import Equipment, Page, Resource, User, UserRole
from app.services.ports import EquipmentRepositoryPort, ResourceRepositoryPort, UnitOfWorkPort

pytestmark = pytest.mark.asyncio
ADMIN = User(1, "admin", "unused", UserRole.ADMIN)
EMPLOYEE = User(2, "alice", "unused", UserRole.EMPLOYEE)
EQUIPMENT = Equipment(id=7, name="Проектор")
ROOM = Resource(10, "Зал", 10, True, datetime(2030, 1, 1, tzinfo=timezone.utc))


@pytest.fixture
def unit_of_work():
    unit_of_work = Mock(spec=UnitOfWorkPort)
    unit_of_work.equipment = AsyncMock(spec=EquipmentRepositoryPort)
    unit_of_work.resources = AsyncMock(spec=ResourceRepositoryPort)
    unit_of_work.resources.get_by_id.return_value = ROOM

    @asynccontextmanager
    async def begin():
        yield

    unit_of_work.begin.side_effect = begin
    return unit_of_work


@pytest.fixture
def service(unit_of_work):
    return EquipmentService(unit_of_work)


async def test_create_trims_equipment_name(service, unit_of_work):
    unit_of_work.equipment.create.return_value = EQUIPMENT

    assert await service.create(ADMIN, "  Проектор\t") == EQUIPMENT
    unit_of_work.equipment.create.assert_awaited_once_with("Проектор")
    unit_of_work.begin.assert_called_once_with()


async def test_employee_cannot_create_equipment(service, unit_of_work):
    with pytest.raises(EquipmentCreationForbiddenError):
        await service.create(EMPLOYEE, "Проектор")
    unit_of_work.begin.assert_not_called()


@pytest.mark.parametrize(
    "name,issue",
    [("", "minimum"), (" \t\n", "minimum"), ("а" * 121, "maximum"), ("а\x00б", "format")],
)
async def test_create_rejects_invalid_name(service, unit_of_work, name, issue):
    with pytest.raises(InvalidEquipmentNameError) as error:
        await service.create(ADMIN, name)

    assert error.value.details[0].field == "name"
    assert error.value.details[0].issue == issue
    unit_of_work.begin.assert_not_called()


async def test_create_propagates_name_conflict(service, unit_of_work):
    failure = EquipmentNameConflictError()
    unit_of_work.equipment.create.side_effect = failure

    with pytest.raises(EquipmentNameConflictError) as error:
        await service.create(ADMIN, EQUIPMENT.name)

    assert error.value is failure


async def test_get_equipment_by_id(service, unit_of_work):
    unit_of_work.equipment.get_by_id.return_value = EQUIPMENT

    assert await service.get_by_id(EQUIPMENT.id) == EQUIPMENT
    unit_of_work.equipment.get_by_id.assert_awaited_once_with(EQUIPMENT.id)


@pytest.mark.parametrize("equipment_id", [99, 0, 2**63])
async def test_get_missing_equipment(service, unit_of_work, equipment_id):
    unit_of_work.equipment.get_by_id.return_value = None

    with pytest.raises(EquipmentNotFoundError):
        await service.get_by_id(equipment_id)

    if equipment_id != 99:
        unit_of_work.equipment.get_by_id.assert_not_awaited()


async def test_list_equipment_with_limit_cap(service, unit_of_work):
    unit_of_work.equipment.count.return_value = 4
    unit_of_work.equipment.list.return_value = [EQUIPMENT]

    page = await service.list(limit=500, offset=2)

    assert page == Page([EQUIPMENT], total=4, limit=100, offset=2)
    assert page.has_more
    unit_of_work.equipment.list.assert_awaited_once_with(100, 2)


async def test_list_equipment_beyond_total(service, unit_of_work):
    unit_of_work.equipment.count.return_value = 1

    assert await service.list(offset=10**30) == Page([], total=1, limit=20, offset=10**30)
    unit_of_work.equipment.list.assert_not_awaited()


@pytest.mark.parametrize(
    "limit,offset,exception",
    [(0, 0, InvalidPaginationLimitError), (10, -1, InvalidPaginationOffsetError)],
)
async def test_list_rejects_invalid_pagination(service, unit_of_work, limit, offset, exception):
    with pytest.raises(exception):
        await service.list(limit, offset)
    unit_of_work.begin.assert_not_called()


async def test_employee_cannot_assign_equipment(service, unit_of_work):
    with pytest.raises(EquipmentAssignmentForbiddenError):
        await service.assign(EMPLOYEE, 10, EQUIPMENT.id)
    unit_of_work.begin.assert_not_called()


async def test_assign_checks_both_entities(service, unit_of_work):
    unit_of_work.equipment.get_by_id.return_value = EQUIPMENT

    await service.assign(ADMIN, 10, EQUIPMENT.id)

    unit_of_work.resources.get_by_id.assert_awaited_once_with(10)
    unit_of_work.equipment.get_by_id.assert_awaited_once_with(EQUIPMENT.id)
    unit_of_work.equipment.assign.assert_awaited_once_with(10, EQUIPMENT.id)
    unit_of_work.begin.assert_called_once_with()


async def test_assign_missing_room(service, unit_of_work):
    unit_of_work.resources.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await service.assign(ADMIN, 10, EQUIPMENT.id)

    unit_of_work.equipment.get_by_id.assert_not_awaited()
    unit_of_work.equipment.assign.assert_not_awaited()


async def test_assign_missing_equipment(service, unit_of_work):
    unit_of_work.equipment.get_by_id.return_value = None

    with pytest.raises(EquipmentNotFoundError):
        await service.assign(ADMIN, 10, EQUIPMENT.id)

    unit_of_work.equipment.assign.assert_not_awaited()


async def test_assign_propagates_duplicate_conflict(service, unit_of_work):
    unit_of_work.equipment.get_by_id.return_value = EQUIPMENT
    failure = EquipmentAlreadyAssignedError()
    unit_of_work.equipment.assign.side_effect = failure

    with pytest.raises(EquipmentAlreadyAssignedError) as error:
        await service.assign(ADMIN, 10, EQUIPMENT.id)

    assert error.value is failure


async def test_list_equipment_for_room(service, unit_of_work):
    unit_of_work.equipment.list_for_resource.return_value = [EQUIPMENT]

    assert await service.list_for_resource(10) == [EQUIPMENT]
    unit_of_work.resources.get_by_id.assert_awaited_once_with(10)
    unit_of_work.equipment.list_for_resource.assert_awaited_once_with(10)


async def test_list_equipment_for_missing_room(service, unit_of_work):
    unit_of_work.resources.get_by_id.return_value = None

    with pytest.raises(ResourceNotFoundError):
        await service.list_for_resource(10)

    unit_of_work.equipment.list_for_resource.assert_not_awaited()
