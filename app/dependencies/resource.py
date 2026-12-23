from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends

from app.infrastructure.database import session_factory
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.ports import UnitOfWorkPort
from app.services.resource import ResourceService


async def get_unit_of_work() -> AsyncIterator[UnitOfWorkPort]:
    async with session_factory() as session:
        yield SqlAlchemyUnitOfWork(session)


def get_resource_service(
    unit_of_work: Annotated[UnitOfWorkPort, Depends(get_unit_of_work)],
) -> ResourceService:
    return ResourceService(unit_of_work)
