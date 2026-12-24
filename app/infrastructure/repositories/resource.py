from collections.abc import Sequence

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mappers.resource import to_service
from app.infrastructure.models import Resource as ResourceORM
from app.infrastructure.models import ResourceEquipment
from app.services.models import Resource


def _resource_filters(
    is_active: bool | None, equipment_id: int | None
) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if is_active is not None:
        conditions.append(ResourceORM.is_active.is_(is_active))
    if equipment_id is not None:
        matching_rooms = select(ResourceEquipment.resource_id).where(
            ResourceEquipment.equipment_id == equipment_id
        )
        conditions.append(ResourceORM.id.in_(matching_rooms))
    return conditions


class ResourceRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, resource_id: int) -> Resource | None:
        resource = await self.session.get(ResourceORM, resource_id)
        return to_service(resource) if resource is not None else None

    async def get_by_id_for_update(self, resource_id: int) -> Resource | None:
        statement = (
            select(ResourceORM)
            .where(ResourceORM.id == resource_id)
            # FOR NO KEY UPDATE совместим с проверкой внешнего ключа на переговорную.
            .with_for_update(key_share=True)
            .execution_options(populate_existing=True)
        )
        resource = await self.session.scalar(statement)
        return to_service(resource) if resource is not None else None

    async def create(
        self, name: str, capacity: int, is_active: bool = True
    ) -> Resource:
        resource = ResourceORM(name=name, capacity=capacity, is_active=is_active)
        self.session.add(resource)
        await self.session.flush()
        return to_service(resource)

    async def list(
        self,
        limit: int,
        offset: int,
        is_active: bool | None = None,
        *,
        equipment_id: int | None = None,
    ) -> Sequence[Resource]:
        statement = (
            select(ResourceORM)
            .where(*_resource_filters(is_active, equipment_id))
            .order_by(ResourceORM.id)
            .limit(limit)
            .offset(offset)
        )
        resources = await self.session.scalars(statement)
        return [to_service(resource) for resource in resources.all()]

    async def count(
        self, is_active: bool | None = None, *, equipment_id: int | None = None
    ) -> int:
        statement = (
            select(func.count())
            .select_from(ResourceORM)
            .where(*_resource_filters(is_active, equipment_id))
        )
        result = await self.session.execute(statement)
        return result.scalar_one()
