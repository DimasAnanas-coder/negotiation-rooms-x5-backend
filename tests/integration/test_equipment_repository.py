from uuid import uuid4

import pytest
import pytest_asyncio

from app.core.exceptions import ErrorType
from app.infrastructure.database import engine, session_factory
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.exceptions import (
    EquipmentAlreadyAssignedError,
    EquipmentNameConflictError,
    EquipmentPersistenceError,
    RepositoryError,
)
from app.services.models import Equipment

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def unit_of_work():
    try:
        async with session_factory() as session:
            yield SqlAlchemyUnitOfWork(session)
    finally:
        await engine.dispose()


async def test_equipment_catalog_returns_service_models(unit_of_work):
    repository = unit_of_work.equipment
    before = await repository.count()
    suffix = uuid4().hex

    first = await repository.create(f"Проектор {suffix}")
    second = await repository.create(f"Доска {suffix}")

    assert first == Equipment(id=first.id, name=f"Проектор {suffix}")
    assert await repository.get_by_id(first.id) == first
    assert await repository.get_by_id(-1) is None
    assert await repository.count() == before + 2
    assert await repository.list(limit=1, offset=before) == [first]
    assert await repository.list(limit=2, offset=before + 1) == [second]


async def test_equipment_assignment_lists_only_equipment_for_requested_room(unit_of_work):
    suffix = uuid4().hex
    first_room = await unit_of_work.resources.create(f"Зал {suffix}", 10)
    second_room = await unit_of_work.resources.create(f"Комната {suffix}", 6)
    repository = unit_of_work.equipment
    projector = await repository.create(f"Проектор {suffix}")
    board = await repository.create(f"Доска {suffix}")

    await repository.assign(first_room.id, board.id)
    await repository.assign(first_room.id, projector.id)
    await repository.assign(second_room.id, projector.id)

    assert await repository.list_for_resource(first_room.id) == [projector, board]
    assert await repository.list_for_resource(second_room.id) == [projector]
    assert await repository.list_for_resource(-1) == []


async def test_duplicate_equipment_name_maps_to_repository_conflict(unit_of_work):
    repository = unit_of_work.equipment
    name = f"ВКС {uuid4().hex}"

    with pytest.raises(EquipmentNameConflictError) as error:
        async with unit_of_work.begin():
            await repository.create(name)
            await repository.create(name)

    assert isinstance(error.value, RepositoryError)
    assert error.value.error_type is ErrorType.CONFLICT
    assert error.value.code == "EQUIPMENT_NAME_EXISTS"
    assert not unit_of_work.session.in_transaction()


async def test_duplicate_assignment_maps_to_repository_conflict(unit_of_work):
    suffix = uuid4().hex
    repository = unit_of_work.equipment

    with pytest.raises(EquipmentAlreadyAssignedError) as error:
        async with unit_of_work.begin():
            room = await unit_of_work.resources.create(f"Зал {suffix}", 10)
            equipment = await repository.create(f"Проектор {suffix}")
            await repository.assign(room.id, equipment.id)
            await repository.assign(room.id, equipment.id)

    assert isinstance(error.value, RepositoryError)
    assert error.value.error_type is ErrorType.CONFLICT
    assert error.value.code == "EQUIPMENT_ALREADY_ASSIGNED"
    assert not unit_of_work.session.in_transaction()


async def test_unrelated_write_error_maps_to_equipment_persistence_error(unit_of_work):
    with pytest.raises(EquipmentPersistenceError) as error:
        async with unit_of_work.begin():
            await unit_of_work.equipment.assign(resource_id=-1, equipment_id=-1)

    assert error.value.error_type is ErrorType.INTERNAL_ERROR
    assert error.value.code == "INTERNAL_ERROR"


async def test_repository_leaves_transaction_control_to_unit_of_work(unit_of_work):
    repository = unit_of_work.equipment
    name = f"Микрофон {uuid4().hex}"

    with pytest.raises(RuntimeError, match="rollback"):
        async with unit_of_work.begin():
            equipment = await repository.create(name)
            assert await repository.get_by_id(equipment.id) == equipment
            raise RuntimeError("rollback")

    assert await repository.get_by_id(equipment.id) is None
