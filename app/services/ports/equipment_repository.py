from collections.abc import Sequence
from typing import Protocol

from app.services.models import Equipment


class EquipmentRepositoryPort(Protocol):
    async def create(self, name: str) -> Equipment:
        ...

    async def get_by_id(self, equipment_id: int) -> Equipment | None:
        ...

    async def list(self, limit: int, offset: int) -> Sequence[Equipment]:
        ...

    async def count(self) -> int:
        ...

    async def assign(self, resource_id: int, equipment_id: int) -> None:
        ...

    async def list_for_resource(self, resource_id: int) -> Sequence[Equipment]:
        ...
