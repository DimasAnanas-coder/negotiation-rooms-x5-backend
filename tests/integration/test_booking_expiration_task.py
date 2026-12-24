import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi import FastAPI

from app.core.config import settings
from app.infrastructure.database import session_factory
from app.infrastructure.models import Booking as BookingORM
from app.infrastructure.repositories.booking import BookingRepository
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.lifespan import lifespan
from app.services.booking import BookingService
from app.services.models import BookingStatus
from app.services.ports import CalendarPort
from app.tasks.booking import run_booking_expiration

from .booking_fixtures import END, START, booking_factory

pytestmark = pytest.mark.asyncio
CUTOFF = datetime(1900, 1, 1, tzinfo=timezone.utc)


@pytest.fixture
def expiration_clock(monkeypatch):
    clock = Mock(wraps=datetime)
    clock.now.return_value = CUTOFF + timedelta(minutes=15)
    monkeypatch.setattr("app.services.booking.datetime", clock)


async def booking_status(booking_id):
    async with session_factory() as session:
        booking = await session.get(BookingORM, booking_id)
        return booking.status


async def wait_for_cancellation(booking_id):
    while await booking_status(booking_id) != BookingStatus.CANCELLED:
        await asyncio.sleep(0.01)


async def test_lifespan_periodically_cancels_only_expired_pending_bookings(
    booking_factory, expiration_clock, monkeypatch
):
    make_booking, resources = booking_factory
    cases = [
        (BookingStatus.PENDING, CUTOFF - timedelta(microseconds=1)),
        (BookingStatus.PENDING, CUTOFF),
        (BookingStatus.PENDING, CUTOFF + timedelta(microseconds=1)),
        (BookingStatus.CONFIRMED, CUTOFF - timedelta(minutes=1)),
        (BookingStatus.CANCELLED, CUTOFF - timedelta(minutes=1)),
    ]
    async with session_factory.begin() as session:
        bookings = [
            make_booking(
                starts_at=START + timedelta(hours=index),
                ends_at=END + timedelta(hours=index),
                status=status,
                created_at=created_at,
            )
            for index, (status, created_at) in enumerate(cases)
        ]
        session.add_all(bookings)
        await session.flush()
        booking_ids = [booking.id for booking in bookings]

    monkeypatch.setattr(settings, "booking_expiration_check_interval", 0.02)
    async with lifespan(FastAPI()):
        await asyncio.wait_for(wait_for_cancellation(booking_ids[0]), timeout=3)
        assert [await booking_status(booking_id) for booking_id in booking_ids] == [
            BookingStatus.CANCELLED,
            BookingStatus.CANCELLED,
            BookingStatus.PENDING,
            BookingStatus.CONFIRMED,
            BookingStatus.CANCELLED,
        ]

        # Эта бронь появится после первой итерации фоновой задачи.
        async with session_factory.begin() as session:
            later_booking = make_booking(resource_id=resources[1], created_at=CUTOFF)
            session.add(later_booking)
            await session.flush()
            later_id = later_booking.id

        await asyncio.wait_for(wait_for_cancellation(later_id), timeout=3)


async def test_concurrent_expiration_tasks_update_each_booking_once(
    booking_factory, expiration_clock
):
    make_booking, _ = booking_factory
    async with session_factory.begin() as session:
        booking = make_booking(created_at=CUTOFF)
        session.add(booking)
        await session.flush()
        booking_id = booking.id

    barrier = asyncio.Barrier(2)
    calendar = AsyncMock(spec=CalendarPort)

    async def expire():
        async with session_factory() as session:
            uow = SqlAlchemyUnitOfWork(session)
            cancel_expired = uow.bookings.cancel_expired_pending

            async def concurrent_cancel(cutoff):
                await barrier.wait()
                return await cancel_expired(cutoff)

            uow.bookings.cancel_expired_pending = concurrent_cancel
            return await BookingService(uow, calendar).cancel_expired_pending()

    results = await asyncio.wait_for(asyncio.gather(expire(), expire()), timeout=5)

    assert sorted(results) == [0, 1]
    assert await booking_status(booking_id) is BookingStatus.CANCELLED
    calendar.get_day.assert_not_awaited()


async def test_stopping_worker_during_update_rolls_back(
    booking_factory, expiration_clock, monkeypatch
):
    make_booking, _ = booking_factory
    async with session_factory.begin() as session:
        booking = make_booking(created_at=CUTOFF)
        session.add(booking)
        await session.flush()
        booking_id = booking.id

    updated = asyncio.Event()
    cancel_expired = BookingRepository.cancel_expired_pending

    async def cancel_and_wait(repository, cutoff):
        count = await cancel_expired(repository, cutoff)
        assert count == 1
        updated.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(BookingRepository, "cancel_expired_pending", cancel_and_wait)
    task = asyncio.create_task(run_booking_expiration(AsyncMock(spec=CalendarPort), 10))
    try:
        await asyncio.wait_for(updated.wait(), timeout=3)
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    assert await booking_status(booking_id) is BookingStatus.PENDING
