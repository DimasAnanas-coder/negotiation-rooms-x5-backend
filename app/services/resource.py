from collections.abc import Sequence
from datetime import date, datetime, time, timedelta, timezone

from app.services.exceptions import (
    InvalidAvailabilityDateError,
    InvalidEquipmentIdError,
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    ResourceCreationForbiddenError,
    ResourceNotFoundError,
)
from app.services.models import (
    AvailabilitySlot,
    CreateResourceData,
    Page,
    Resource,
    ResourceAvailability,
    User,
    UserRole,
)
from app.services.ports import UnitOfWorkPort
from app.services.timezones import MOSCOW_TZ


class ResourceService:
    def __init__(self, unit_of_work: UnitOfWorkPort):
        self.unit_of_work = unit_of_work

    async def get_by_id(self, resource_id: int) -> Resource:
        async with self.unit_of_work.begin():
            resource = await self.unit_of_work.resources.get_by_id(resource_id)
            if resource is None:
                raise ResourceNotFoundError(resource_id)
            return resource

    async def get_availability(self, resource_id: int, day: date) -> ResourceAvailability:
        if day == date.min:
            raise InvalidAvailabilityDateError()

        day_start = datetime.combine(day, time.min, tzinfo=MOSCOW_TZ).astimezone(timezone.utc)
        day_end = day_start + timedelta(days=1)

        async with self.unit_of_work.begin():
            resource = await self.unit_of_work.resources.get_by_id(resource_id)
            if resource is None:
                raise ResourceNotFoundError(resource_id)
            if not resource.is_active:
                return ResourceAvailability(resource_id, day, slots=())
            bookings = await self.unit_of_work.bookings.list_active_overlapping(
                resource_id, day_start, day_end
            )

        slots = []
        cursor = day_start
        # Брони идут по времени начала, поэтому каждый раз ищем зазор до следующей.
        for booking in bookings:
            if cursor < booking.starts_at:
                slots.append(AvailabilitySlot(cursor, booking.starts_at))
            cursor = max(cursor, min(booking.ends_at, day_end))
        if cursor < day_end:
            slots.append(AvailabilitySlot(cursor, day_end))
        return ResourceAvailability(resource_id, day, tuple(slots))

    async def create(self, current_user: User, data: CreateResourceData) -> Resource:
        if current_user.role != UserRole.ADMIN:
            raise ResourceCreationForbiddenError()

        async with self.unit_of_work.begin():
            return await self.unit_of_work.resources.create(
                data.name, data.capacity, data.is_active
            )

    async def list(
        self,
        limit: int = 20,
        offset: int = 0,
        is_active: bool | None = None,
        *,
        equipment_id: int | None = None,
    ) -> Page[Resource]:
        if limit < 1:
            raise InvalidPaginationLimitError()
        if offset < 0:
            raise InvalidPaginationOffsetError()
        if equipment_id is not None and not 1 <= equipment_id <= 2**63 - 1:
            raise InvalidEquipmentIdError()
        limit = min(limit, 100)

        async with self.unit_of_work.begin():
            total = await self.unit_of_work.resources.count(is_active, equipment_id=equipment_id)
            data: Sequence[Resource] = []
            if offset < total:
                data = await self.unit_of_work.resources.list(
                    limit, offset, is_active, equipment_id=equipment_id
                )
            return Page(data=data, total=total, limit=limit, offset=offset)
