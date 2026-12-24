from datetime import date, datetime

from pydantic import BaseModel, Field

from .pagination import Pagination


class CreateResourceRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    capacity: int = Field(ge=1, le=500)
    is_active: bool = True


class ResourceResponse(BaseModel):
    id: int
    name: str
    capacity: int
    is_active: bool
    created_at: datetime


class ResourceListResponse(BaseModel):
    data: list[ResourceResponse]
    pagination: Pagination


class AvailabilitySlot(BaseModel):
    starts_at: datetime
    ends_at: datetime


class AvailabilityResponse(BaseModel):
    resource_id: int
    date: date
    slots: list[AvailabilitySlot]
