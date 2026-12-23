import asyncio
from dataclasses import replace
from datetime import timedelta
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from sqlalchemy import delete

from app.infrastructure.database import session_factory
from app.infrastructure.models import Booking as BookingORM
from app.infrastructure.models import BookingIdempotency as BookingIdempotencyORM
from app.infrastructure.models import User as UserORM
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.booking import BookingService
from app.services.exceptions import (
    BookingLimitReachedError,
    IdempotencyMismatchError,
    IdempotencyPersistenceError,
    SlotTakenError,
)
from app.services.models import (
    Booking,
    BookingStatus,
    CalendarDay,
    CreateBookingData,
    User,
    UserRole,
)
from app.services.ports import CalendarPort

from .booking_fixtures import END, START, booking_factory

pytestmark = pytest.mark.asyncio


async def create(user_id, data, key, calendar=None):
    user = User(user_id, "test", "unused", UserRole.EMPLOYEE)
    if calendar is None:
        calendar = AsyncMock(spec=CalendarPort)
        calendar.get_day.return_value = CalendarDay(True)
    async with session_factory() as session:
        service = BookingService(SqlAlchemyUnitOfWork(session), calendar)
        return await service.create(user, data, key)


async def test_persist_and_replay_original_response(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    data = CreateBookingData(resources[0], START, END)
    calendar = AsyncMock(spec=CalendarPort)
    calendar.get_day.return_value = CalendarDay(True, is_stale=True)
    original = await create(user_id, data, key, calendar)
    assert original.status is BookingStatus.PENDING
    assert original.calendar_data_stale

    async with session_factory() as session:
        uow = SqlAlchemyUnitOfWork(session)
        async with uow.begin():
            assert await uow.bookings.get_by_id(original.id) == original
            assert (await uow.idempotency.get(user_id, key)).response == original
            await uow.bookings.update_status(original.id, BookingStatus.CONFIRMED)

    assert await create(user_id, data, key, calendar) == original
    calendar.get_day.assert_awaited_once()
    with pytest.raises(IdempotencyMismatchError):
        await create(user_id, replace(data, resource_id=resources[1]), key)
    with pytest.raises(SlotTakenError):
        await create(user_id, data, uuid4())


async def test_concurrent_same_key_creates_one_booking(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    data = CreateBookingData(resources[0], START, END)
    key = uuid4()
    barrier = asyncio.Barrier(2)
    calendar = AsyncMock(spec=CalendarPort)

    async def get_day(day):
        await barrier.wait()
        return CalendarDay(True)

    calendar.get_day.side_effect = get_day
    results = await asyncio.wait_for(
        asyncio.gather(
            create(user_id, data, key, calendar),
            create(user_id, data, key, calendar),
        ),
        timeout=10,
    )
    assert results[0] == results[1]
    async with session_factory() as session:
        uow = SqlAlchemyUnitOfWork(session)
        assert await uow.bookings.count(user_id) == 1
        assert (await uow.idempotency.get(user_id, key)).response == results[0]


async def test_concurrent_same_key_with_different_data(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    results = await asyncio.wait_for(
        asyncio.gather(
            *(create(user_id, CreateBookingData(room, START, END), key) for room in resources),
            return_exceptions=True,
        ),
        timeout=10,
    )
    assert sum(isinstance(result, Booking) for result in results) == 1
    assert sum(isinstance(result, IdempotencyMismatchError) for result in results) == 1
    async with session_factory() as session:
        assert await SqlAlchemyUnitOfWork(session).bookings.count(user_id) == 1


async def test_concurrent_overlap_between_users(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    async with session_factory.begin() as session:
        other_user = UserORM(username=f"booking-race-{uuid4().hex}", password_hash="unused")
        session.add(other_user)
        await session.flush()
        other_user_id = other_user.id

    data = CreateBookingData(resources[0], START, END)
    barrier = asyncio.Barrier(2)

    async def attempt(owner_id):
        calendar = AsyncMock(spec=CalendarPort)
        calendar.get_day.return_value = CalendarDay(True)
        async with session_factory() as session:
            uow = SqlAlchemyUnitOfWork(session)
            has_overlap = uow.bookings.has_overlap

            async def check_overlap(*args):
                result = await has_overlap(*args)
                assert result is False
                await barrier.wait()
                return result

            uow.bookings.has_overlap = check_overlap
            service = BookingService(uow, calendar)
            user = User(owner_id, "test", "unused", UserRole.EMPLOYEE)
            return await service.create(user, data, uuid4())

    try:
        results = await asyncio.wait_for(
            asyncio.gather(attempt(user_id), attempt(other_user_id), return_exceptions=True),
            timeout=10,
        )
        assert sum(isinstance(result, Booking) for result in results) == 1
        assert sum(isinstance(result, SlotTakenError) for result in results) == 1
    finally:
        async with session_factory.begin() as session:
            await session.execute(
                delete(BookingIdempotencyORM).where(BookingIdempotencyORM.user_id == other_user_id)
            )
            await session.execute(delete(BookingORM).where(BookingORM.user_id == other_user_id))
            await session.execute(delete(UserORM).where(UserORM.id == other_user_id))


async def test_concurrent_limit_check(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    for hour in range(4):
        offset = timedelta(hours=hour)
        data = CreateBookingData(resources[0], START + offset, END + offset)
        await create(user_id, data, uuid4())

    offset = timedelta(hours=4)
    results = await asyncio.wait_for(
        asyncio.gather(
            *(
                create(
                    user_id,
                    CreateBookingData(resource, START + offset, END + offset),
                    uuid4(),
                )
                for resource in resources
            ),
            return_exceptions=True,
        ),
        timeout=10,
    )
    assert sum(isinstance(result, Booking) for result in results) == 1
    assert sum(isinstance(result, BookingLimitReachedError) for result in results) == 1
    async with session_factory() as session:
        assert await SqlAlchemyUnitOfWork(session).bookings.count(user_id) == 5


async def test_failed_idempotency_save_rolls_back_booking(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    data = CreateBookingData(resources[0], START, END)
    key = uuid4()
    calendar = AsyncMock(spec=CalendarPort)
    calendar.get_day.return_value = CalendarDay(True)

    async with session_factory() as session:
        uow = SqlAlchemyUnitOfWork(session)
        uow.idempotency.save = AsyncMock(side_effect=IdempotencyPersistenceError())
        service = BookingService(uow, calendar)
        with pytest.raises(IdempotencyPersistenceError):
            user = User(user_id, "test", "unused", UserRole.EMPLOYEE)
            await service.create(user, data, key)
        assert not session.in_transaction()

    async with session_factory() as session:
        uow = SqlAlchemyUnitOfWork(session)
        assert await uow.bookings.count(user_id) == 0
        assert await uow.idempotency.get(user_id, key) is None
    assert (await create(user_id, data, key)).status is BookingStatus.PENDING
