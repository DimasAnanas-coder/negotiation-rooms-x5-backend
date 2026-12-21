from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User
from app.ports import UserRepositoryPort


class UserRepository(UserRepositoryPort):
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_username(self, username: str) -> User | None:
        statement = select(User).where(User.username == username)
        return await self.session.scalar(statement)

    async def get_by_id(self, user_id: int) -> User | None:
        return await self.session.get(User, user_id)
