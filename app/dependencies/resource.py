from typing import Annotated

from fastapi import Depends

from app.services.ports import UnitOfWorkPort
from app.services.resource import ResourceService

from .unit_of_work import get_unit_of_work


def get_resource_service(
    unit_of_work: Annotated[UnitOfWorkPort, Depends(get_unit_of_work)],
) -> ResourceService:
    return ResourceService(unit_of_work)
