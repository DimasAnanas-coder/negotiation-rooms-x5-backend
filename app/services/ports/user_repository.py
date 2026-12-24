from collections.abc import Sequence
from typing import Protocol

from app.services.models import CreateUserData, User


class UserRepositoryPort(Protocol):
    async def get_by_username(self, username: str) -> User | None:
        ...

    async def get_by_id(self, user_id: int) -> User | None:
        ...

    async def get_by_id_for_update(self, user_id: int) -> User | None:
        ...

    async def create_many_if_absent(
        self, users: Sequence[CreateUserData]
    ) -> Sequence[User]:
        ...
