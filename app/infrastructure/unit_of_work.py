from sqlalchemy.ext.asyncio import AsyncSession, AsyncSessionTransaction

from app.infrastructure.repositories.resource import ResourceRepository
from app.infrastructure.repositories.user import UserRepository


class SqlAlchemyUnitOfWork:
    def __init__(self, session: AsyncSession):
        self.session = session
        self._users = UserRepository(session)
        self._resources = ResourceRepository(session)

    @property
    def users(self) -> UserRepository:
        return self._users

    @property
    def resources(self) -> ResourceRepository:
        return self._resources

    def begin(self) -> AsyncSessionTransaction:
        return self.session.begin()
