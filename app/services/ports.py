from collections.abc import Sequence
from contextlib import AbstractAsyncContextManager
from typing import Protocol

from app.infrastructure.models import Resource, User


class UserRepositoryPort(Protocol):
    async def get_by_username(self, username: str) -> User | None:
        ...

    async def get_by_id(self, user_id: int) -> User | None:
        ...


class ResourceRepositoryPort(Protocol):
    async def get_by_id(self, resource_id: int) -> Resource | None:
        ...

    async def create(
        self, name: str, capacity: int, is_active: bool = True
    ) -> Resource:
        ...

    async def list(
        self, limit: int, offset: int, is_active: bool | None = None
    ) -> Sequence[Resource]:
        ...

    async def count(self, is_active: bool | None = None) -> int:
        ...


class UnitOfWorkPort(Protocol):
    @property
    def resources(self) -> ResourceRepositoryPort:
        ...

    def begin(self) -> AbstractAsyncContextManager[object]:
        ...
