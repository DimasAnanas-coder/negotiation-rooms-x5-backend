import asyncio
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError

from app.core.exceptions import ErrorType
from app.infrastructure.database import session_factory
from app.infrastructure.models import Booking as BookingORM
from app.infrastructure.models import User as UserORM
from app.infrastructure.repositories.booking import BookingRepository
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.exceptions import (
    BookingPersistenceError,
    RepositoryError,
    SlotTakenError,
)
from app.services.models import (
    Booking,
    BookingFilters,
    BookingSort,
    BookingStatus,
    CreateBookingData,
)

from .booking_fixtures import END, START, booking_factory

pytestmark = pytest.mark.asyncio


async def create_booking(user_id, data, calendar_data_stale=False):
    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        async with unit_of_work.begin():
            return await unit_of_work.bookings.create(user_id, data, calendar_data_stale)


async def test_create_and_get_return_service_models(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    data = CreateBookingData(resource_ids[0], START, END, "Meeting")

    created = await create_booking(user_id, data, calendar_data_stale=True)

    assert type(created) is Booking
    assert created.resource_id == data.resource_id
    assert created.user_id == user_id
    assert created.starts_at == START
    assert created.ends_at == END
    assert created.comment == data.comment
    assert created.status is BookingStatus.PENDING
    assert created.calendar_data_stale is True
    assert created.created_at.utcoffset() is not None

    async with session_factory() as session:
        repository = BookingRepository(session)
        assert await repository.get_by_id(created.id) == created
        assert await repository.get_by_id(-1) is None
        assert await repository.get_by_id_for_update(-1) is None


async def test_get_by_id_for_update_locks_row(booking_factory):
    make_booking, resource_ids = booking_factory
    created = await create_booking(
        make_booking().user_id, CreateBookingData(resource_ids[0], START, END)
    )

    async with session_factory.begin() as session:
        repository = BookingRepository(session)
        assert await repository.get_by_id_for_update(created.id) == created

        with pytest.raises(DBAPIError) as error:
            async with session_factory.begin() as observer:
                await observer.scalar(
                    select(BookingORM)
                    .where(BookingORM.id == created.id)
                    .with_for_update(nowait=True)
                )
        assert error.value.orig.sqlstate == "55P03"

        confirmed = await repository.update_status(created.id, BookingStatus.CONFIRMED)
        assert confirmed.status is BookingStatus.CONFIRMED
        assert await repository.get_by_id(created.id) == confirmed
        assert await repository.update_status(-1, BookingStatus.CANCELLED) is None

    async with session_factory() as session:
        assert await BookingRepository(session).get_by_id(created.id) == confirmed


async def test_list_and_count_filter_owner_and_sort(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    async with session_factory() as session:
        other_user = UserORM(
            username=f"booking-other-{uuid4().hex}", password_hash="unused"
        )
        session.add(other_user)
        await session.flush()
        first = make_booking(
            starts_at=START + timedelta(hours=2),
            ends_at=END + timedelta(hours=2),
            created_at=START + timedelta(minutes=5),
        )
        second = make_booking(
            status=BookingStatus.CONFIRMED,
            created_at=START + timedelta(minutes=3),
        )
        third = make_booking(
            resource_id=resource_ids[1],
            status=BookingStatus.CANCELLED,
            created_at=START + timedelta(minutes=1),
        )
        foreign = make_booking(resource_id=resource_ids[1], user_id=other_user.id)
        session.add_all([first, second, third, foreign])
        await session.flush()

        repository = BookingRepository(session)
        assert await repository.count(user_id) == 3
        assert await repository.count(other_user.id) == 1
        assert [item.id for item in await repository.list(user_id, 10, 0)] == [
            second.id,
            third.id,
            first.id,
        ]
        assert [item.id for item in await repository.list(user_id, 1, 1)] == [third.id]
        assert await repository.list(user_id, 10, 3) == []

        expected_orders = {
            BookingSort.STARTS_AT_DESC: [first.id, third.id, second.id],
            BookingSort.CREATED_AT: [third.id, second.id, first.id],
            BookingSort.CREATED_AT_DESC: [first.id, second.id, third.id],
        }
        for sort, expected in expected_orders.items():
            items = await repository.list(user_id, 10, 0, sort=sort)
            assert [item.id for item in items] == expected

        filters = BookingFilters(
            resource_id=resource_ids[0],
            status=BookingStatus.CONFIRMED,
            starts_from=START,
            starts_to=START + timedelta(hours=2),
        )
        assert await repository.count(user_id, filters) == 1
        items = await repository.list(user_id, 10, 0, filters)
        assert [item.id for item in items] == [second.id]
        assert await repository.count(
            user_id,
            BookingFilters(starts_from=START, starts_to=START + timedelta(hours=2)),
        ) == 2
        assert await repository.count_active_by_user(user_id, START) == 2
        assert await repository.count_active_by_user(user_id, END) == 1
        await session.rollback()


async def test_overlap_queries_ignore_cancelled_and_adjacent_bookings(booking_factory):
    make_booking, resource_ids = booking_factory
    async with session_factory() as session:
        first = make_booking()
        adjacent = make_booking(
            starts_at=END,
            ends_at=END + timedelta(hours=1),
            status=BookingStatus.CONFIRMED,
        )
        cancelled = make_booking(status=BookingStatus.CANCELLED)
        session.add_all([first, adjacent, cancelled])
        await session.flush()

        repository = BookingRepository(session)
        assert await repository.has_overlap(resource_ids[0], START, END)
        assert not await repository.has_overlap(resource_ids[1], START, END)
        assert not await repository.has_overlap(
            resource_ids[0], START - timedelta(hours=1), START
        )
        overlapping = await repository.list_active_overlapping(
            resource_ids[0], START, END + timedelta(hours=1)
        )
        assert [item.id for item in overlapping] == [first.id, adjacent.id]
        assert all(type(item) is Booking for item in overlapping)

        await repository.update_status(first.id, BookingStatus.CANCELLED)
        assert not await repository.has_overlap(resource_ids[0], START, END)
        assert await repository.list_active_overlapping(resource_ids[0], START, END) == []
        await session.rollback()


async def test_conflicting_creation_raises_domain_error_and_rolls_back(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    data = CreateBookingData(resource_ids[0], START, END)
    first = await create_booking(user_id, data)

    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        with pytest.raises(SlotTakenError) as error:
            async with unit_of_work.begin():
                await unit_of_work.bookings.create(user_id, data)
        assert error.value.error_type is ErrorType.CONFLICT
        assert error.value.code == "SLOT_TAKEN"
        assert not session.in_transaction()

        async with unit_of_work.begin():
            assert await unit_of_work.bookings.get_by_id(first.id) == first
            assert await unit_of_work.bookings.count(user_id) == 1


async def test_concurrent_create_reports_slot_taken(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    data = CreateBookingData(resource_ids[0], START, END)

    async def attempt():
        try:
            await create_booking(user_id, data)
        except SlotTakenError:
            return False
        return True

    results = await asyncio.wait_for(asyncio.gather(attempt(), attempt()), timeout=10)
    assert sorted(results) == [False, True]


async def test_status_update_conflict_is_mapped(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    data = CreateBookingData(resource_ids[0], START, END)
    first = await create_booking(user_id, data)
    async with session_factory.begin() as session:
        await BookingRepository(session).update_status(first.id, BookingStatus.CANCELLED)
    await create_booking(user_id, data)

    with pytest.raises(SlotTakenError):
        async with session_factory.begin() as session:
            await BookingRepository(session).update_status(first.id, BookingStatus.CONFIRMED)

    async with session_factory() as session:
        cancelled = await BookingRepository(session).get_by_id(first.id)
        assert cancelled.status is BookingStatus.CANCELLED


async def test_unrelated_integrity_error_is_mapped_to_repository_error(booking_factory):
    _, resource_ids = booking_factory
    data = CreateBookingData(resource_ids[0], START, END)

    with pytest.raises(BookingPersistenceError) as error:
        await create_booking(-1, data)
    assert isinstance(error.value, RepositoryError)
    assert error.value.error_type is ErrorType.INTERNAL_ERROR
    assert error.value.code == "INTERNAL_ERROR"


async def test_cancel_expired_pending_only_affects_matching_bookings(booking_factory):
    make_booking, _ = booking_factory
    cutoff = datetime(1970, 1, 1, tzinfo=timezone.utc)
    async with session_factory() as session:
        before = await session.scalar(
            select(func.count())
            .select_from(BookingORM)
            .where(
                BookingORM.status == BookingStatus.PENDING,
                BookingORM.created_at <= cutoff,
            )
        )
        cases = [
            (BookingStatus.PENDING, cutoff - timedelta(seconds=1)),
            (BookingStatus.PENDING, cutoff),
            (BookingStatus.PENDING, cutoff + timedelta(seconds=1)),
            (BookingStatus.CONFIRMED, cutoff - timedelta(seconds=1)),
            (BookingStatus.CANCELLED, cutoff - timedelta(seconds=1)),
        ]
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

        repository = BookingRepository(session)
        assert await repository.cancel_expired_pending(cutoff) == before + 2
        statuses = [(await repository.get_by_id(item.id)).status for item in bookings]
        assert statuses == [
            BookingStatus.CANCELLED,
            BookingStatus.CANCELLED,
            BookingStatus.PENDING,
            BookingStatus.CONFIRMED,
            BookingStatus.CANCELLED,
        ]
        await session.rollback()
