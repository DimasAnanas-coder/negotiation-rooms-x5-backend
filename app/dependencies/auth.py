from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.infrastructure.database import session_factory
from app.infrastructure.models import User
from app.infrastructure.repositories.user import UserRepository
from app.services.auth import AuthService
from app.services.exceptions import AuthenticationRequiredError
from app.services.ports import UserRepositoryPort

bearer_scheme = HTTPBearer(scheme_name="bearerAuth", auto_error=False)


async def get_user_repository() -> AsyncIterator[UserRepositoryPort]:
    async with session_factory() as session:
        yield UserRepository(session)


def get_auth_service(
    repository: Annotated[UserRepositoryPort, Depends(get_user_repository)],
) -> AuthService:
    return AuthService(repository)


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ],
    auth_service: Annotated[AuthService, Depends(get_auth_service)],
) -> User:
    if credentials is None:
        raise AuthenticationRequiredError()

    return await auth_service.get_current_user(credentials.credentials)
