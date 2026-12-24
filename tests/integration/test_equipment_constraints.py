from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.infrastructure.database import engine, session_factory
from app.infrastructure.models import Equipment, Resource, ResourceEquipment

pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture
async def session():
    try:
        async with session_factory() as session:
            yield session
    finally:
        await engine.dispose()


async def create_equipment_and_rooms(session):
    suffix = uuid4().hex
    equipment = Equipment(name=f"Проектор {suffix}")
    rooms = [Resource(name=f"Переговорная {index} {suffix}", capacity=6) for index in (1, 2)]
    session.add_all([equipment, *rooms])
    await session.flush()
    return equipment, rooms


async def test_equipment_can_be_assigned_to_multiple_rooms(session):
    equipment, rooms = await create_equipment_and_rooms(session)
    session.add_all(
        [
            ResourceEquipment(resource_id=room.id, equipment_id=equipment.id)
            for room in rooms
        ]
    )
    await session.flush()

    assigned_rooms = await session.scalars(
        select(ResourceEquipment.resource_id)
        .where(ResourceEquipment.equipment_id == equipment.id)
        .order_by(ResourceEquipment.resource_id)
    )
    assert assigned_rooms.all() == [room.id for room in rooms]


async def test_duplicate_equipment_name_is_rejected(session):
    equipment, _ = await create_equipment_and_rooms(session)
    session.add(Equipment(name=equipment.name))

    with pytest.raises(IntegrityError) as error:
        await session.flush()

    assert error.value.orig.__cause__.constraint_name == "uq_equipment_name"


@pytest.mark.parametrize("name", ["", " \t\n"])
async def test_blank_equipment_name_is_rejected(session, name):
    session.add(Equipment(name=name))

    with pytest.raises(IntegrityError) as error:
        await session.flush()

    assert error.value.orig.__cause__.constraint_name == "ck_equipment_name_not_blank"


async def test_duplicate_equipment_assignment_is_rejected(session):
    equipment, rooms = await create_equipment_and_rooms(session)
    session.add_all(
        [
            ResourceEquipment(resource_id=rooms[0].id, equipment_id=equipment.id)
            for _ in range(2)
        ]
    )

    with pytest.raises(IntegrityError) as error:
        await session.flush()

    assert error.value.orig.sqlstate == "23505"


@pytest.mark.parametrize("missing", ["resource", "equipment"])
async def test_equipment_assignment_requires_existing_parents(session, missing):
    equipment, rooms = await create_equipment_and_rooms(session)
    session.add(
        ResourceEquipment(
            resource_id=-1 if missing == "resource" else rooms[0].id,
            equipment_id=-1 if missing == "equipment" else equipment.id,
        )
    )

    with pytest.raises(IntegrityError) as error:
        await session.flush()

    assert error.value.orig.sqlstate == "23503"


async def test_deleting_room_or_equipment_removes_its_assignments(session):
    equipment, rooms = await create_equipment_and_rooms(session)
    room_ids = [room.id for room in rooms]
    equipment_id = equipment.id
    session.add_all(
        [
            ResourceEquipment(resource_id=room_id, equipment_id=equipment_id)
            for room_id in room_ids
        ]
    )
    await session.flush()

    assignments = select(ResourceEquipment.resource_id).where(
        ResourceEquipment.equipment_id == equipment_id
    )
    await session.delete(rooms[0])
    await session.flush()
    assert (await session.scalars(assignments)).all() == [room_ids[1]]

    await session.delete(equipment)
    await session.flush()
    assert (await session.scalars(assignments)).all() == []
    assert await session.get(Resource, room_ids[1]) is not None
