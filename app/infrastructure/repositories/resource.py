from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mappers.resource import to_service
from app.infrastructure.models import Resource as ResourceORM
from app.services.models import Resource


class ResourceRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, resource_id: int) -> Resource | None:
        resource = await self.session.get(ResourceORM, resource_id)
        return to_service(resource) if resource is not None else None

    async def create(
        self, name: str, capacity: int, is_active: bool = True
    ) -> Resource:
        resource = ResourceORM(name=name, capacity=capacity, is_active=is_active)
        self.session.add(resource)
        await self.session.flush()
        return to_service(resource)

    async def list(
        self, limit: int, offset: int, is_active: bool | None = None
    ) -> Sequence[Resource]:
        statement = select(ResourceORM)
        if is_active is not None:
            statement = statement.where(ResourceORM.is_active.is_(is_active))

        statement = statement.order_by(ResourceORM.id).limit(limit).offset(offset)
        resources = await self.session.scalars(statement)
        return [to_service(resource) for resource in resources.all()]

    async def count(self, is_active: bool | None = None) -> int:
        statement = select(func.count()).select_from(ResourceORM)
        if is_active is not None:
            statement = statement.where(ResourceORM.is_active.is_(is_active))

        result = await self.session.execute(statement)
        return result.scalar_one()
