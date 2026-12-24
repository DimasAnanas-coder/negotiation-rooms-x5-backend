from dataclasses import dataclass
from datetime import date, datetime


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
class AvailabilitySlot:
    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True)
class ResourceAvailability:
    resource_id: int
    day: date
    slots: tuple[AvailabilitySlot, ...]
