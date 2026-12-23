from collections.abc import Sequence

from app.services.exceptions import (
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    ResourceCreationForbiddenError,
    ResourceNotFoundError,
)
from app.services.models import CreateResourceData, Page, Resource, User, UserRole
from app.services.ports import UnitOfWorkPort


class ResourceService:
    def __init__(self, unit_of_work: UnitOfWorkPort):
        self.unit_of_work = unit_of_work

    async def get_by_id(self, resource_id: int) -> Resource:
        async with self.unit_of_work.begin():
            resource = await self.unit_of_work.resources.get_by_id(resource_id)
            if resource is None:
                raise ResourceNotFoundError(resource_id)
            return resource

    async def create(self, current_user: User, data: CreateResourceData) -> Resource:
        if current_user.role != UserRole.ADMIN:
            raise ResourceCreationForbiddenError()

        async with self.unit_of_work.begin():
            return await self.unit_of_work.resources.create(
                data.name, data.capacity, data.is_active
            )

    async def list(
        self, limit: int = 20, offset: int = 0, is_active: bool | None = None
    ) -> Page[Resource]:
        if limit < 1:
            raise InvalidPaginationLimitError()
        if offset < 0:
            raise InvalidPaginationOffsetError()
        limit = min(limit, 100)

        async with self.unit_of_work.begin():
            total = await self.unit_of_work.resources.count(is_active)
            data: Sequence[Resource] = []
            if offset < total:
                data = await self.unit_of_work.resources.list(limit, offset, is_active)
            return Page(data=data, total=total, limit=limit, offset=offset)
