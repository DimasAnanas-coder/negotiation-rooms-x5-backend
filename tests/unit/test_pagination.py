from datetime import datetime, timedelta, timezone

import pytest

from app.services.models import Booking, BookingStatus, Page, Resource


def test_page_supports_resources_and_bookings():
    now = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
    resource = Resource(1, "Meeting room", 10, True, now)
    booking = Booking(
        id=1,
        resource_id=resource.id,
        user_id=1,
        starts_at=now,
        ends_at=now + timedelta(hours=1),
        status=BookingStatus.PENDING,
        comment=None,
        created_at=now,
    )

    resources = Page[Resource](data=[resource], total=1, limit=20, offset=0)
    bookings = Page[Booking](data=[booking], total=1, limit=20, offset=0)

    assert resources.data[0] == resource
    assert bookings.data[0] == booking
    assert not resources.has_more
    assert not bookings.has_more


@pytest.mark.parametrize(
    "data,total,offset,expected_has_more",
    [
        ([1, 2], 5, 0, True),
        ([5], 5, 4, False),
        ([], 0, 0, False),
        ([], 5, 10, False),
    ],
)
def test_page_has_more(data, total, offset, expected_has_more):
    page = Page[int](data=data, total=total, limit=2, offset=offset)

    assert page.has_more is expected_has_more
