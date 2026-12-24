from datetime import datetime, timedelta, timezone

import pytest

from app.infrastructure.database import session_factory
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.models import AvailabilitySlot, BookingStatus
from app.services.resource import ResourceService

from .booking_fixtures import booking_factory

pytestmark = pytest.mark.asyncio


async def test_availability_excludes_only_active_bookings_of_requested_room(booking_factory):
    make_booking, resources = booking_factory
    day_start = datetime(2029, 12, 31, 21, tzinfo=timezone.utc)
    day = (day_start + timedelta(hours=3)).date()
    cases = [
        (resources[0], -1, 2, BookingStatus.PENDING),
        (resources[0], 2, 3, BookingStatus.CONFIRMED),
        (resources[0], 5, 6, BookingStatus.CANCELLED),
        (resources[1], 10, 11, BookingStatus.PENDING),
        (resources[0], 22, 25, BookingStatus.CONFIRMED),
    ]
    async with session_factory.begin() as session:
        session.add_all(
            [
                make_booking(
                    resource_id=resource_id,
                    starts_at=day_start + timedelta(hours=start),
                    ends_at=day_start + timedelta(hours=end),
                    status=status,
                )
                for resource_id, start, end, status in cases
            ]
        )

    async with session_factory() as session:
        service = ResourceService(SqlAlchemyUnitOfWork(session))
        availability = await service.get_availability(resources[0], day)

    assert availability.slots == (
        AvailabilitySlot(day_start + timedelta(hours=3), day_start + timedelta(hours=22)),
    )
