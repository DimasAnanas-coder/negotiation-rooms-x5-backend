from datetime import datetime, timezone

from app.infrastructure.mappers.booking import to_service
from app.infrastructure.models import Booking as BookingORM
from app.services.models import Booking, BookingStatus


def test_booking_mapper_copies_all_fields():
    starts_at = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
    ends_at = datetime(2030, 1, 1, 11, tzinfo=timezone.utc)
    created_at = datetime(2026, 12, 23, tzinfo=timezone.utc)
    model = BookingORM(
        id=42,
        resource_id=10,
        user_id=5,
        starts_at=starts_at,
        ends_at=ends_at,
        status=BookingStatus.CONFIRMED,
        comment="Meeting",
        created_at=created_at,
        calendar_data_stale=True,
    )

    assert to_service(model) == Booking(
        id=42,
        resource_id=10,
        user_id=5,
        starts_at=starts_at,
        ends_at=ends_at,
        status=BookingStatus.CONFIRMED,
        comment="Meeting",
        created_at=created_at,
        calendar_data_stale=True,
    )
