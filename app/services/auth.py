import asyncio

from app.core.security import create_access_token, hash_password, verify_password
from app.ports import UserRepositoryPort
from app.services.exceptions import InvalidCredentialsError


# Verify an Argon2 hash even when the login is unknown.
dummy_password_hash = hash_password("dummy-password")


class AuthService:
    def __init__(self, user_repository: UserRepositoryPort):
        self.user_repository = user_repository

    async def authenticate(self, username: str, password: str) -> str:
        user = await self.user_repository.get_by_username(username)
        password_hash = user.password_hash if user is not None else dummy_password_hash
        password_valid = await asyncio.to_thread(verify_password, password, password_hash)

        if user is None or not password_valid:
            raise InvalidCredentialsError()

        return create_access_token(user.id)
