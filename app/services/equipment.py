from collections.abc import Sequence

from app.services.exceptions import (
    EquipmentAssignmentForbiddenError,
    EquipmentCreationForbiddenError,
    EquipmentNotFoundError,
    InvalidEquipmentNameError,
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    ResourceNotFoundError,
)
from app.services.models import Equipment, Page, User, UserRole
from app.services.ports import UnitOfWorkPort


class EquipmentService:
    def __init__(self, unit_of_work: UnitOfWorkPort):
        self.unit_of_work = unit_of_work

    async def create(self, current_user: User, name: str) -> Equipment:
        if current_user.role != UserRole.ADMIN:
            raise EquipmentCreationForbiddenError()

        name = name.strip()
        if not name:
            raise InvalidEquipmentNameError("minimum", "Название оборудования не может быть пустым")
        if len(name) > 120:
            raise InvalidEquipmentNameError(
                "maximum", "Название оборудования не может быть длиннее 120 символов"
            )
        if "\x00" in name:
            raise InvalidEquipmentNameError("format", "Название содержит недопустимый символ")

        async with self.unit_of_work.begin():
            return await self.unit_of_work.equipment.create(name)

    async def get_by_id(self, equipment_id: int) -> Equipment:
        async with self.unit_of_work.begin():
            return await self._require_equipment(equipment_id)

    async def list(self, limit: int = 20, offset: int = 0) -> Page[Equipment]:
        if limit < 1:
            raise InvalidPaginationLimitError()
        if offset < 0:
            raise InvalidPaginationOffsetError()
        limit = min(limit, 100)

        async with self.unit_of_work.begin():
            total = await self.unit_of_work.equipment.count()
            data: Sequence[Equipment] = []
            if offset < total:
                data = await self.unit_of_work.equipment.list(limit, offset)
            return Page(data=data, total=total, limit=limit, offset=offset)

    async def assign(self, current_user: User, resource_id: int, equipment_id: int) -> None:
        if current_user.role != UserRole.ADMIN:
            raise EquipmentAssignmentForbiddenError()

        async with self.unit_of_work.begin():
            await self._require_resource(resource_id)
            await self._require_equipment(equipment_id)
            await self.unit_of_work.equipment.assign(resource_id, equipment_id)

    async def list_for_resource(self, resource_id: int) -> Sequence[Equipment]:
        async with self.unit_of_work.begin():
            await self._require_resource(resource_id)
            return await self.unit_of_work.equipment.list_for_resource(resource_id)

    async def _require_equipment(self, equipment_id: int) -> Equipment:
        if 1 <= equipment_id <= 2**63 - 1:
            equipment = await self.unit_of_work.equipment.get_by_id(equipment_id)
            if equipment is not None:
                return equipment
        raise EquipmentNotFoundError(equipment_id)

    async def _require_resource(self, resource_id: int) -> None:
        if 1 <= resource_id <= 2**63 - 1:
            resource = await self.unit_of_work.resources.get_by_id(resource_id)
            if resource is not None:
                return
        raise ResourceNotFoundError(resource_id)
