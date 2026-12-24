from datetime import datetime

from pydantic import BaseModel, Field

from app.services.models import BookingSort, BookingStatus

from .pagination import Pagination


class CreateBookingRequest(BaseModel):
    resource_id: int = Field(ge=1, le=2**63 - 1, json_schema_extra={"format": "int64"})
    starts_at: datetime
    ends_at: datetime
    comment: str | None = Field(default=None, max_length=500)


class BookingListQuery(BaseModel):
    limit: int = Field(default=20, ge=1, json_schema_extra={"maximum": 100})
    offset: int = Field(default=0, ge=0)
    resource_id: int | None = Field(default=None, ge=-(2**63), le=2**63 - 1)
    status: BookingStatus | None = None
    starts_from: datetime | None = Field(default=None, alias="from")
    starts_to: datetime | None = Field(default=None, alias="to")
    sort: str = BookingSort.STARTS_AT.value


class BookingResponse(BaseModel):
    id: int
    resource_id: int
    user_id: int
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    comment: str | None
    created_at: datetime
    calendar_data_stale: bool = False


class BookingListResponse(BaseModel):
    data: list[BookingResponse]
    pagination: Pagination
