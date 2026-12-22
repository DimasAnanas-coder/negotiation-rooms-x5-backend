from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Resource
from app.ports import ResourceRepositoryPort


class ResourceRepository(ResourceRepositoryPort):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_id(self, resource_id: int) -> Resource | None:
        return await self.session.get(Resource, resource_id)

    async def create(
        self, name: str, capacity: int, is_active: bool = True
    ) -> Resource:
        resource = Resource(name=name, capacity=capacity, is_active=is_active)
        self.session.add(resource)
        await self.session.flush()
        return resource

    async def list(
        self, limit: int, offset: int, is_active: bool | None = None
    ) -> Sequence[Resource]:
        statement = select(Resource)
        if is_active is not None:
            statement = statement.where(Resource.is_active.is_(is_active))

        statement = statement.order_by(Resource.id).limit(limit).offset(offset)
        resources = await self.session.scalars(statement)
        return resources.all()

    async def count(self, is_active: bool | None = None) -> int:
        statement = select(func.count()).select_from(Resource)
        if is_active is not None:
            statement = statement.where(Resource.is_active.is_(is_active))

        result = await self.session.execute(statement)
        return result.scalar_one()
