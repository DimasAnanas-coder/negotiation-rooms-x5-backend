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
