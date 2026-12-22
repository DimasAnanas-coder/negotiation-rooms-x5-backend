from sqlalchemy.ext.asyncio import AsyncSession, AsyncSessionTransaction

from app.ports import UnitOfWorkPort
from app.repositories.resource import ResourceRepository


class SqlAlchemyUnitOfWork(UnitOfWorkPort):
    def __init__(self, session: AsyncSession):
        self.session = session
        self._resources = ResourceRepository(session)

    @property
    def resources(self) -> ResourceRepository:
        return self._resources

    def begin(self) -> AsyncSessionTransaction:
        return self.session.begin()
