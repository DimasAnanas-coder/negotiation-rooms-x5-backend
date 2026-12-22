from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mappers.user import to_service
from app.infrastructure.models import User as UserORM
from app.services.models import User


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_username(self, username: str) -> User | None:
        statement = select(UserORM).where(UserORM.username == username)
        user = await self.session.scalar(statement)
        return to_service(user) if user is not None else None

    async def get_by_id(self, user_id: int) -> User | None:
        user = await self.session.get(UserORM, user_id)
        return to_service(user) if user is not None else None
