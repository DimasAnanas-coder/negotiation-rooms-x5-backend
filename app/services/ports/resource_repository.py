from collections.abc import Sequence
from typing import Protocol

from app.services.models import Resource


class ResourceRepositoryPort(Protocol):
    async def get_by_id(self, resource_id: int) -> Resource | None:
        ...

    async def get_by_id_for_update(self, resource_id: int) -> Resource | None:
        ...

    async def create(
        self, name: str, capacity: int, is_active: bool = True
    ) -> Resource:
        ...

    async def list(
        self,
        limit: int,
        offset: int,
        is_active: bool | None = None,
        *,
        equipment_id: int | None = None,
    ) -> Sequence[Resource]:
        ...

    async def count(
        self, is_active: bool | None = None, *, equipment_id: int | None = None
    ) -> int:
        ...
