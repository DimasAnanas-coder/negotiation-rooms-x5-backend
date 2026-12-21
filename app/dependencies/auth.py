from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends

from app.core.database import session_factory
from app.ports import UserRepositoryPort
from app.repositories.user import UserRepository
from app.services.auth import AuthService


async def get_user_repository() -> AsyncIterator[UserRepositoryPort]:
    async with session_factory() as session:
        yield UserRepository(session)


def get_auth_service(
    repository: Annotated[UserRepositoryPort, Depends(get_user_repository)],
) -> AuthService:
    return AuthService(repository)
