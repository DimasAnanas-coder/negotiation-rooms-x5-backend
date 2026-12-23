import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import delete
from sqlalchemy.exc import DBAPIError

from app.infrastructure.database import engine, session_factory
from app.infrastructure.models import Booking, Resource, User
from app.services.models import BookingStatus

pytestmark = pytest.mark.asyncio

START = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
END = START + timedelta(hours=1)


@pytest_asyncio.fixture
async def booking_factory():
    prefix = f"booking-check-{uuid4().hex}"

    try:
        async with session_factory.begin() as session:
            user = User(username=prefix, password_hash="unused")
            room = Resource(name=f"{prefix}-first", capacity=10)
            other_room = Resource(name=f"{prefix}-second", capacity=10)
            session.add_all([user, room, other_room])
            await session.flush()
            user_id = user.id
            resource_ids = [room.id, other_room.id]

        def make_booking(**overrides):
            fields = {
                "resource_id": resource_ids[0],
                "user_id": user_id,
                "starts_at": START,
                "ends_at": END,
            }
            fields.update(overrides)
            return Booking(**fields)

        try:
            yield make_booking, resource_ids
        finally:
            async with session_factory.begin() as session:
                await session.execute(
                    delete(Booking).where(Booking.resource_id.in_(resource_ids))
                )
                await session.execute(
                    delete(Resource).where(Resource.id.in_(resource_ids))
                )
                await session.execute(delete(User).where(User.id == user_id))
    finally:
        await engine.dispose()


async def insert_bookings(*bookings):
    async with session_factory.begin() as session:
        session.add_all(bookings)
        await session.flush()


async def assert_rejected(booking, sqlstate):
    with pytest.raises(DBAPIError) as error:
        await insert_bookings(booking)
    assert error.value.orig.sqlstate == sqlstate


async def test_booking_database_defaults(booking_factory):
    make_booking, _ = booking_factory
    booking = make_booking()

    await insert_bookings(booking)

    assert booking.id > 0
    assert booking.status is BookingStatus.PENDING
    assert booking.comment is None
    assert booking.calendar_data_stale is False
    assert booking.created_at.utcoffset() is not None


@pytest.mark.parametrize(
    "existing_status", [BookingStatus.PENDING, BookingStatus.CONFIRMED]
)
@pytest.mark.parametrize("new_status", [BookingStatus.PENDING, BookingStatus.CONFIRMED])
async def test_active_bookings_cannot_overlap(
    booking_factory, existing_status, new_status
):
    make_booking, _ = booking_factory
    await insert_bookings(make_booking(status=existing_status))

    overlapping = make_booking(
        starts_at=START + timedelta(minutes=15),
        ends_at=END + timedelta(minutes=15),
        status=new_status,
    )
    await assert_rejected(overlapping, "23P01")


async def test_overlapping_interval_in_different_timezone_is_rejected(booking_factory):
    make_booking, _ = booking_factory
    await insert_bookings(make_booking())
    moscow = timezone(timedelta(hours=3))

    await assert_rejected(
        make_booking(
            starts_at=START.astimezone(moscow), ends_at=END.astimezone(moscow)
        ),
        "23P01",
    )


async def test_adjacent_bookings_and_different_rooms_are_allowed(booking_factory):
    make_booking, resource_ids = booking_factory
    bookings = [
        make_booking(),
        make_booking(starts_at=END, ends_at=END + timedelta(hours=1)),
        make_booking(resource_id=resource_ids[1]),
    ]

    await insert_bookings(*bookings)

    assert len({booking.id for booking in bookings}) == 3


async def test_cancelling_booking_releases_slot(booking_factory):
    make_booking, _ = booking_factory
    first = make_booking()
    await insert_bookings(first)

    async with session_factory.begin() as session:
        stored = await session.get(Booking, first.id)
        stored.status = BookingStatus.CANCELLED

    second = make_booking(status=BookingStatus.CONFIRMED)
    await insert_bookings(second)
    await insert_bookings(make_booking(status=BookingStatus.CANCELLED))

    with pytest.raises(DBAPIError) as error:
        async with session_factory.begin() as session:
            cancelled = await session.get(Booking, first.id)
            cancelled.status = BookingStatus.PENDING
            await session.flush()
    assert error.value.orig.sqlstate == "23P01"


@pytest.mark.parametrize("minutes", [-15, 0, 14, 481])
async def test_invalid_booking_duration_is_rejected(booking_factory, minutes):
    make_booking, _ = booking_factory
    await assert_rejected(
        make_booking(ends_at=START + timedelta(minutes=minutes)), "23514"
    )


async def test_booking_duration_boundaries_are_allowed(booking_factory):
    make_booking, resource_ids = booking_factory
    await insert_bookings(
        make_booking(ends_at=START + timedelta(minutes=15)),
        make_booking(resource_id=resource_ids[1], ends_at=START + timedelta(hours=8)),
    )


@pytest.mark.parametrize(
    "delta", [timedelta(minutes=1), timedelta(seconds=1), timedelta(microseconds=1)]
)
async def test_start_must_be_aligned_to_quarter_hour(booking_factory, delta):
    make_booking, _ = booking_factory
    await assert_rejected(
        make_booking(starts_at=START + delta, ends_at=END + delta), "23514"
    )


@pytest.mark.parametrize(
    "overrides,sqlstate",
    [
        ({"resource_id": -1}, "23503"),
        ({"user_id": -1}, "23503"),
        ({"status": "invalid"}, "23514"),
        ({"comment": "x" * 501}, "22001"),
    ],
)
async def test_booking_other_database_constraints(booking_factory, overrides, sqlstate):
    make_booking, _ = booking_factory
    await assert_rejected(make_booking(**overrides), sqlstate)


async def test_concurrent_overlapping_bookings_only_one_succeeds(booking_factory):
    make_booking, _ = booking_factory

    async def attempt():
        try:
            await insert_bookings(make_booking())
        except DBAPIError as error:
            assert error.orig.sqlstate == "23P01"
            return False
        return True

    results = await asyncio.wait_for(asyncio.gather(attempt(), attempt()), timeout=10)

    assert sorted(results) == [False, True]
