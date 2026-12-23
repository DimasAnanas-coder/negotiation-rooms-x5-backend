import asyncio
from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from app.core.exceptions import ErrorType
from app.infrastructure.database import session_factory
from app.infrastructure.models import BookingIdempotency as BookingIdempotencyORM
from app.infrastructure.models import User as UserORM
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.services.exceptions import (
    IdempotencyMismatchError,
    IdempotencyPersistenceError,
    RepositoryError,
)
from app.services.idempotency import booking_request_hash, replay_booking
from app.services.models import Booking, BookingStatus, CreateBookingData

from .booking_fixtures import END, START, booking_factory

pytestmark = pytest.mark.asyncio


async def create_once(user_id, key, data):
    request_hash = booking_request_hash(data)
    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        async with unit_of_work.begin():
            assert await unit_of_work.users.get_by_id_for_update(user_id) is not None
            previous = await unit_of_work.idempotency.get(user_id, key)
            if previous is not None:
                return replay_booking(previous, request_hash)

            booking = await unit_of_work.bookings.create(
                user_id, data, calendar_data_stale=True
            )
            record = await unit_of_work.idempotency.save(key, request_hash, booking)
            return record.response


async def test_user_row_lock_is_held_until_transaction_ends(booking_factory):
    make_booking, _ = booking_factory
    user_id = make_booking().user_id
    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        async with unit_of_work.begin():
            assert await unit_of_work.users.get_by_id_for_update(user_id) is not None
            with pytest.raises(DBAPIError) as error:
                async with session_factory.begin() as observer:
                    await observer.scalar(
                        select(UserORM)
                        .where(UserORM.id == user_id)
                        .with_for_update(nowait=True)
                    )
            assert error.value.orig.sqlstate == "55P03"

    async with session_factory() as session:
        async with SqlAlchemyUnitOfWork(session).begin():
            user = await session.scalar(
                select(UserORM).where(UserORM.id == user_id).with_for_update(nowait=True)
            )
            assert user is not None


async def test_replay_preserves_original_response_after_booking_is_confirmed(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    data = CreateBookingData(resource_ids[0], START, END, "Meeting")
    original = await create_once(user_id, key, data)

    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        async with unit_of_work.begin():
            confirmed = await unit_of_work.bookings.update_status(
                original.id, BookingStatus.CONFIRMED
            )
            assert confirmed.status is BookingStatus.CONFIRMED

    replayed = await create_once(user_id, key, data)

    assert type(replayed) is Booking
    assert replayed == original
    assert replayed.status is BookingStatus.PENDING
    assert replayed.calendar_data_stale is True
    async with session_factory() as session:
        record = await SqlAlchemyUnitOfWork(session).idempotency.get(user_id, key)
        assert record.booking_id == original.id
        assert record.key == key
        assert record.request_hash == booking_request_hash(data)
        assert record.created_at.utcoffset() is not None


async def test_same_key_with_different_data_is_conflict(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    data = CreateBookingData(resource_ids[0], START, END)
    original = await create_once(user_id, key, data)

    with pytest.raises(IdempotencyMismatchError) as error:
        await create_once(user_id, key, replace(data, resource_id=resource_ids[1]))
    assert error.value.error_type is ErrorType.CONFLICT
    assert error.value.code == "IDEMPOTENCY_MISMATCH"
    assert await create_once(user_id, key, data) == original


async def test_concurrent_replays_create_one_booking(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    data = CreateBookingData(resource_ids[0], START, END)

    results = await asyncio.wait_for(
        asyncio.gather(create_once(user_id, key, data), create_once(user_id, key, data)),
        timeout=10,
    )

    assert results[0] == results[1]
    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        assert await unit_of_work.bookings.count(user_id) == 1
        assert await unit_of_work.idempotency.get(user_id, key) is not None
        records = await session.scalars(
            select(BookingIdempotencyORM).where(BookingIdempotencyORM.user_id == user_id)
        )
        assert len(records.all()) == 1


async def test_concurrent_different_requests_with_same_key_conflict(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    first = CreateBookingData(resource_ids[0], START, END)
    second = replace(first, resource_id=resource_ids[1])

    async def attempt(data):
        try:
            return await create_once(user_id, key, data)
        except IdempotencyMismatchError:
            return None

    results = await asyncio.wait_for(
        asyncio.gather(attempt(first), attempt(second)), timeout=10
    )

    assert sum(result is None for result in results) == 1
    async with session_factory() as session:
        assert await SqlAlchemyUnitOfWork(session).bookings.count(user_id) == 1


async def test_rollback_removes_booking_and_idempotency_record(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    data = CreateBookingData(resource_ids[0], START, END)

    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        with pytest.raises(RuntimeError, match="rollback test"):
            async with unit_of_work.begin():
                booking = await unit_of_work.bookings.create(user_id, data)
                await unit_of_work.idempotency.save(key, booking_request_hash(data), booking)
                raise RuntimeError("rollback test")
        assert not session.in_transaction()

    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        assert await unit_of_work.bookings.get_by_id(booking.id) is None
        assert await unit_of_work.idempotency.get(user_id, key) is None


async def test_database_duplicate_key_rolls_back_second_booking(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    first_data = CreateBookingData(resource_ids[0], START, END)
    original = await create_once(user_id, key, first_data)
    second_data = replace(first_data, resource_id=resource_ids[1])

    with pytest.raises(IdempotencyPersistenceError) as error:
        async with session_factory() as session:
            unit_of_work = SqlAlchemyUnitOfWork(session)
            async with unit_of_work.begin():
                second = await unit_of_work.bookings.create(user_id, second_data)
                await unit_of_work.idempotency.save(
                    key, booking_request_hash(second_data), second
                )
    assert isinstance(error.value, RepositoryError)
    assert error.value.error_type is ErrorType.INTERNAL_ERROR
    assert error.value.code == "INTERNAL_ERROR"

    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        assert await unit_of_work.bookings.get_by_id(second.id) is None
        assert (await unit_of_work.idempotency.get(user_id, key)).response == original


async def test_key_is_scoped_to_user(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    key = uuid4()
    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        other_user = UserORM(
            username=f"idem-other-{uuid4().hex}", password_hash="unused"
        )
        session.add(other_user)
        await session.flush()
        results = []
        owners_and_rooms = ((user_id, resource_ids[0]), (other_user.id, resource_ids[1]))
        for owner, resource_id in owners_and_rooms:
            data = CreateBookingData(resource_id, START, END)
            booking = await unit_of_work.bookings.create(owner, data)
            record = await unit_of_work.idempotency.save(
                key, booking_request_hash(data), booking
            )
            results.append(record)

        assert results[0].response.id != results[1].response.id
        for result in results:
            assert await unit_of_work.idempotency.get(result.user_id, key) == result
        await session.rollback()


async def test_user_lock_serializes_booking_limit_check(booking_factory):
    make_booking, resource_ids = booking_factory
    user_id = make_booking().user_id
    for index in range(4):
        data = CreateBookingData(
            resource_ids[0], START + timedelta(hours=index), END + timedelta(hours=index)
        )
        await create_once(user_id, uuid4(), data)

    async def attempt(resource_id):
        async with session_factory() as session:
            unit_of_work = SqlAlchemyUnitOfWork(session)
            async with unit_of_work.begin():
                await unit_of_work.users.get_by_id_for_update(user_id)
                active = await unit_of_work.bookings.count_active_by_user(user_id, START)
                if active >= 5:
                    return False
                data = CreateBookingData(
                    resource_id, START + timedelta(hours=4), END + timedelta(hours=4)
                )
                await unit_of_work.bookings.create(user_id, data)
                return True

    results = await asyncio.wait_for(
        asyncio.gather(attempt(resource_ids[0]), attempt(resource_ids[1])), timeout=10
    )
    assert sorted(results) == [False, True]
    async with session_factory() as session:
        unit_of_work = SqlAlchemyUnitOfWork(session)
        assert await unit_of_work.bookings.count_active_by_user(user_id, START) == 5
