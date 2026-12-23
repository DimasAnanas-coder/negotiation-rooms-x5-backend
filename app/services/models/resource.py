from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Resource:
    id: int
    name: str
    capacity: int
    is_active: bool
    created_at: datetime


@dataclass(frozen=True)
class CreateResourceData:
    name: str
    capacity: int
    is_active: bool = True


@dataclass(frozen=True)
class ResourcePage:
    data: Sequence[Resource]
    total: int
    limit: int
    offset: int

    @property
    def has_more(self) -> bool:
        return self.offset + len(self.data) < self.total
