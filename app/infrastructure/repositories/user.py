from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.infrastructure.mappers.user import to_service
from app.infrastructure.models import User as UserORM
from app.services.models import CreateUserData, User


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

    async def get_by_id_for_update(self, user_id: int) -> User | None:
        statement = (
            select(UserORM)
            .where(UserORM.id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        user = await self.session.scalar(statement)
        return to_service(user) if user is not None else None

    async def create_many_if_absent(
        self, users: Sequence[CreateUserData]
    ) -> Sequence[User]:
        if not users:
            return []

        values = [
            {
                "username": user.username,
                "password_hash": user.password_hash,
                "role": user.role,
            }
            for user in users
        ]
        statement = (
            insert(UserORM)
            .values(values)
            .on_conflict_do_nothing(index_elements=[UserORM.username])
            .returning(UserORM)
        )
        created_users = await self.session.scalars(statement)
        return [to_service(user) for user in created_users.all()]
