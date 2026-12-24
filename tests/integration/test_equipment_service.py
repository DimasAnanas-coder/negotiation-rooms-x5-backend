import asyncio
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.infrastructure.database import session_factory
from app.infrastructure.models import Equipment as EquipmentORM
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.equipment import EquipmentService
from app.services.exceptions import EquipmentAlreadyAssignedError, EquipmentNameConflictError
from app.services.models import User, UserRole

from .booking_fixtures import booking_factory

pytestmark = pytest.mark.asyncio


async def test_equipment_catalog_and_concurrent_assignment(booking_factory):
    make_booking, resources = booking_factory
    admin = User(make_booking().user_id, "admin", "unused", UserRole.ADMIN)
    name = f"Проектор {uuid4().hex}"

    try:
        async with session_factory() as session:
            service = EquipmentService(SqlAlchemyUnitOfWork(session))
            before = (await service.list()).total
            equipment = await service.create(admin, f" {name} ")
            assert equipment.name == name
            assert await service.get_by_id(equipment.id) == equipment
            page = await service.list(limit=1, offset=before)
            assert page.data == [equipment]
            assert page.total == before + 1

            with pytest.raises(EquipmentNameConflictError):
                await service.create(admin, name)
            assert await service.get_by_id(equipment.id) == equipment

        barrier = asyncio.Barrier(2)

        async def assign():
            async with session_factory() as session:
                service = EquipmentService(SqlAlchemyUnitOfWork(session))
                await barrier.wait()
                await service.assign(admin, resources[0], equipment.id)

        results = await asyncio.wait_for(
            asyncio.gather(assign(), assign(), return_exceptions=True), timeout=5
        )
        assert results.count(None) == 1
        assert sum(isinstance(result, EquipmentAlreadyAssignedError) for result in results) == 1

        async with session_factory() as session:
            service = EquipmentService(SqlAlchemyUnitOfWork(session))
            assert await service.list_for_resource(resources[0]) == [equipment]
            assert await service.list_for_resource(resources[1]) == []
    finally:
        async with session_factory.begin() as session:
            await session.execute(delete(EquipmentORM).where(EquipmentORM.name == name))
