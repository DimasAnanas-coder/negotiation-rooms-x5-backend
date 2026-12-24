from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mappers.equipment import to_service
from app.infrastructure.models import Equipment as EquipmentORM
from app.infrastructure.models import ResourceEquipment
from app.services.exceptions import (
    EquipmentAlreadyAssignedError,
    EquipmentNameConflictError,
    EquipmentPersistenceError,
)
from app.services.models import Equipment


class EquipmentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, name: str) -> Equipment:
        equipment = EquipmentORM(name=name)
        self.session.add(equipment)
        await self._flush()
        return to_service(equipment)

    async def get_by_id(self, equipment_id: int) -> Equipment | None:
        equipment = await self.session.get(EquipmentORM, equipment_id)
        return to_service(equipment) if equipment is not None else None

    async def list(self, limit: int, offset: int) -> Sequence[Equipment]:
        statement = select(EquipmentORM).order_by(EquipmentORM.id).limit(limit).offset(offset)
        equipment = await self.session.scalars(statement)
        return [to_service(item) for item in equipment.all()]

    async def count(self) -> int:
        statement = select(func.count()).select_from(EquipmentORM)
        result = await self.session.execute(statement)
        return result.scalar_one()

    async def assign(self, resource_id: int, equipment_id: int) -> None:
        self.session.add(
            ResourceEquipment(resource_id=resource_id, equipment_id=equipment_id)
        )
        await self._flush()

    async def list_for_resource(self, resource_id: int) -> Sequence[Equipment]:
        statement = (
            select(EquipmentORM)
            .join(ResourceEquipment, ResourceEquipment.equipment_id == EquipmentORM.id)
            .where(ResourceEquipment.resource_id == resource_id)
            .order_by(EquipmentORM.id)
        )
        equipment = await self.session.scalars(statement)
        return [to_service(item) for item in equipment.all()]

    async def _flush(self) -> None:
        try:
            await self.session.flush()
        except DBAPIError as error:
            original = error.orig
            constraint = getattr(original.__cause__, "constraint_name", None)
            if getattr(original, "sqlstate", None) == "23505":
                if constraint == "uq_equipment_name":
                    raise EquipmentNameConflictError() from error
                if constraint == "resource_equipment_pkey":
                    raise EquipmentAlreadyAssignedError() from error
            raise EquipmentPersistenceError() from error
