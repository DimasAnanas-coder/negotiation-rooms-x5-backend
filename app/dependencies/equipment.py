from typing import Annotated

from fastapi import Depends

from app.services.equipment import EquipmentService
from app.services.ports import UnitOfWorkPort

from .unit_of_work import get_unit_of_work


def get_equipment_service(
    unit_of_work: Annotated[UnitOfWorkPort, Depends(get_unit_of_work)],
) -> EquipmentService:
    return EquipmentService(unit_of_work)
