from collections.abc import AsyncIterator

from app.infrastructure.database import session_factory
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.ports import UnitOfWorkPort


async def get_unit_of_work() -> AsyncIterator[UnitOfWorkPort]:
    async with session_factory() as session:
        yield SqlAlchemyUnitOfWork(session)
