import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import delete

from app.core.config import settings
from app.core.security import create_access_token
from app.dependencies.calendar import get_calendar
from app.infrastructure.database import session_factory
from app.infrastructure.models import Booking as BookingORM
from app.infrastructure.models import BookingIdempotency as BookingIdempotencyORM
from app.infrastructure.models import User as UserORM
from app.infrastructure.repositories.booking import BookingRepository
from app.infrastructure.repositories.resource import ResourceRepository
from app.infrastructure.unit_of_work import SqlAlchemyUnitOfWork
from app.main import app
from app.services.booking import BookingService
from app.services.exceptions import (
    BookingAccessForbiddenError,
    BookingConfirmationExpiredError,
    BookingInvalidStateError,
    BookingLimitReachedError,
    BookingNotFoundError,
    IdempotencyMismatchError,
    IdempotencyPersistenceError,
    SlotTakenError,
)
from app.services.models import (
    Booking,
    BookingFilters,
    BookingSort,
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


async def test_read_bookings_with_owner_filters_and_pagination(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    async with session_factory.begin() as session:
        other_user = UserORM(username=f"booking-reader-{uuid4().hex}", password_hash="unused")
        session.add(other_user)
        await session.flush()
        other_user_id = other_user.id
        first = make_booking(created_at=START + timedelta(minutes=2))
        second = make_booking(
            starts_at=END,
            ends_at=END + timedelta(hours=1),
            status=BookingStatus.CONFIRMED,
            created_at=START + timedelta(minutes=1),
        )
        third = make_booking(
            resource_id=resources[1],
            status=BookingStatus.CANCELLED,
            created_at=START,
        )
        foreign = make_booking(resource_id=resources[1], user_id=other_user_id)
        session.add_all([first, second, third, foreign])
        await session.flush()
        first_id, second_id, third_id, foreign_id = first.id, second.id, third.id, foreign.id

    user = User(user_id, "test", "unused", UserRole.EMPLOYEE)
    other = User(other_user_id, "other", "unused", UserRole.ADMIN)
    calendar = AsyncMock(spec=CalendarPort)

    try:
        async with session_factory() as session:
            service = BookingService(SqlAlchemyUnitOfWork(session), calendar)
            booking = await service.get_by_id(user, first_id)
            assert booking.id == first_id
            assert booking.status is BookingStatus.PENDING

            with pytest.raises(BookingAccessForbiddenError):
                await service.get_by_id(other, first_id)
            with pytest.raises(BookingAccessForbiddenError):
                await service.get_by_id(user, foreign_id)
            with pytest.raises(BookingNotFoundError):
                await service.get_by_id(user, 2**63 - 1)

            page = await service.list(user, limit=2)
            assert [item.id for item in page.data] == [first_id, third_id]
            assert page.total == 3
            assert page.has_more
            tail = await service.list(user, limit=2, offset=2)
            assert [item.id for item in tail.data] == [second_id]
            assert tail.total == 3
            assert not tail.has_more

            orders = {
                BookingSort.STARTS_AT_DESC: [second_id, third_id, first_id],
                BookingSort.CREATED_AT: [third_id, second_id, first_id],
                BookingSort.CREATED_AT_DESC: [first_id, second_id, third_id],
            }
            for sort, expected in orders.items():
                sorted_page = await service.list(user, sort=sort)
                assert [item.id for item in sorted_page.data] == expected

            filters = BookingFilters(
                resource_id=resources[0],
                status=BookingStatus.CONFIRMED,
                starts_from=END,
                starts_to=END + timedelta(hours=1),
            )
            filtered = await service.list(user, filters=filters)
            assert [item.id for item in filtered.data] == [second_id]
            assert filtered.total == 1

            boundary = await service.list(
                user, filters=BookingFilters(starts_from=START, starts_to=END)
            )
            assert [item.id for item in boundary.data] == [first_id, third_id]
            assert boundary.total == 2
            empty = await service.list(
                user, filters=BookingFilters(starts_from=END, starts_to=END)
            )
            assert empty.data == []
            assert empty.total == 0

            other_page = await service.list(other)
            assert [item.id for item in other_page.data] == [foreign_id]
            assert other_page.total == 1
            calendar.get_day.assert_not_awaited()
    finally:
        async with session_factory.begin() as session:
            await session.execute(delete(BookingORM).where(BookingORM.user_id == other_user_id))
            await session.execute(delete(UserORM).where(UserORM.id == other_user_id))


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


async def test_confirm_cancel_and_book_same_slot_again(booking_factory):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    user = User(user_id, "test", "unused", UserRole.EMPLOYEE)
    data = CreateBookingData(resources[0], START, END)
    key = uuid4()
    original = await create(user_id, data, key)
    calendar = AsyncMock(spec=CalendarPort)

    async with session_factory() as session:
        service = BookingService(SqlAlchemyUnitOfWork(session), calendar)
        confirmed = await service.confirm(user, original.id)
        assert confirmed == replace(original, status=BookingStatus.CONFIRMED)
        assert await service.get_by_id(user, original.id) == confirmed
        with pytest.raises(BookingInvalidStateError):
            await service.confirm(user, original.id)

        cancelled = await service.cancel(user, original.id)
        assert cancelled == replace(original, status=BookingStatus.CANCELLED)
        assert await service.get_by_id(user, original.id) == cancelled
        with pytest.raises(BookingInvalidStateError):
            await service.cancel(user, original.id)
        with pytest.raises(BookingInvalidStateError):
            await service.confirm(user, original.id)

        assert await service.create(user, data, key) == original
        calendar.get_day.assert_not_awaited()

    new_booking = await create(user_id, data, uuid4())
    assert new_booking.id != original.id
    assert new_booking.status is BookingStatus.PENDING


async def test_expired_pending_booking_cannot_be_confirmed(booking_factory):
    make_booking, _ = booking_factory
    created_at = datetime.now(timezone.utc) - timedelta(minutes=16)
    async with session_factory.begin() as session:
        booking = make_booking(created_at=created_at)
        session.add(booking)
        await session.flush()
        booking_id, user_id = booking.id, booking.user_id

    user = User(user_id, "test", "unused", UserRole.EMPLOYEE)
    calendar = AsyncMock(spec=CalendarPort)
    async with session_factory() as session:
        service = BookingService(SqlAlchemyUnitOfWork(session), calendar)
        with pytest.raises(BookingConfirmationExpiredError):
            await service.confirm(user, booking_id)
        assert (await service.get_by_id(user, booking_id)).status is BookingStatus.PENDING
        assert (await service.cancel(user, booking_id)).status is BookingStatus.CANCELLED
        calendar.get_day.assert_not_awaited()


@pytest.mark.parametrize(
    "actions,final_status",
    [
        (("confirm", "confirm"), BookingStatus.CONFIRMED),
        (("cancel", "cancel"), BookingStatus.CANCELLED),
        (("confirm", "cancel"), BookingStatus.CANCELLED),
    ],
)
async def test_concurrent_status_transitions(booking_factory, actions, final_status):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    user = User(user_id, "test", "unused", UserRole.EMPLOYEE)
    data = CreateBookingData(resources[0], START, END)
    original = await create(user_id, data, uuid4())
    barrier = asyncio.Barrier(2)
    calendar = AsyncMock(spec=CalendarPort)

    async def attempt(action):
        async with session_factory() as session:
            uow = SqlAlchemyUnitOfWork(session)
            get_by_id_for_update = uow.bookings.get_by_id_for_update

            async def get_locked(booking_id):
                await barrier.wait()
                return await get_by_id_for_update(booking_id)

            uow.bookings.get_by_id_for_update = get_locked
            service = BookingService(uow, calendar)
            return await getattr(service, action)(user, original.id)

    results = await asyncio.wait_for(
        asyncio.gather(*(attempt(action) for action in actions), return_exceptions=True),
        timeout=10,
    )
    if actions[0] == actions[1]:
        assert sum(isinstance(result, Booking) for result in results) == 1
        assert sum(isinstance(result, BookingInvalidStateError) for result in results) == 1
    else:
        confirmed, cancelled = results
        assert isinstance(cancelled, Booking)
        assert cancelled.status is BookingStatus.CANCELLED
        assert isinstance(confirmed, (Booking, BookingInvalidStateError))
        if isinstance(confirmed, Booking):
            assert confirmed.status is BookingStatus.CONFIRMED

    async with session_factory() as session:
        service = BookingService(SqlAlchemyUnitOfWork(session), calendar)
        assert (await service.get_by_id(user, original.id)).status is final_status
    calendar.get_day.assert_not_awaited()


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


@pytest.mark.parametrize(
    "scenario", ["same_slot", "overlapping_slots", "adjacent_slots", "different_rooms"]
)
async def test_concurrent_booking_requests_between_users(booking_factory, monkeypatch, scenario):
    make_booking, resources = booking_factory
    user_id = make_booking().user_id
    async with session_factory.begin() as session:
        other_user = UserORM(username=f"booking-race-{uuid4().hex}", password_hash="unused")
        session.add(other_user)
        await session.flush()
        other_user_id = other_user.id

    barrier = asyncio.Barrier(2)
    overlap_results = []
    lock_resource = ResourceRepository.get_by_id_for_update
    has_overlap = BookingRepository.has_overlap

    async def lock_together(repository, resource_id):
        if scenario != "different_rooms":
            await barrier.wait()
        return await lock_resource(repository, resource_id)

    async def check_overlap(repository, resource_id, starts_at, ends_at):
        if scenario == "different_rooms":
            await barrier.wait()
        result = await has_overlap(repository, resource_id, starts_at, ends_at)
        overlap_results.append(result)
        return result

    monkeypatch.setattr(ResourceRepository, "get_by_id_for_update", lock_together)
    monkeypatch.setattr(BookingRepository, "has_overlap", check_overlap)
    monkeypatch.setattr(settings, "jwt_secret_key", SecretStr("booking-race-test-signing-key-32-bytes"))
    calendar = AsyncMock(spec=CalendarPort)
    calendar.get_day.return_value = CalendarDay(True)
    monkeypatch.setitem(app.dependency_overrides, get_calendar, lambda: calendar)

    second_room = resources[1] if scenario == "different_rooms" else resources[0]
    offsets = {"overlapping_slots": timedelta(minutes=30), "adjacent_slots": END - START}
    second_offset = offsets.get(scenario, timedelta())

    try:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test/api/v1",
        ) as client:
            async def attempt(owner_id, room_id, offset):
                return await client.post(
                    "/bookings",
                    headers={
                        "Authorization": f"Bearer {create_access_token(owner_id)}",
                        "Idempotency-Key": str(uuid4()),
                    },
                    json={
                        "resource_id": room_id,
                        "starts_at": (START + offset).isoformat(),
                        "ends_at": (END + offset).isoformat(),
                    },
                )

            responses = await asyncio.wait_for(
                asyncio.gather(
                    attempt(user_id, resources[0], timedelta()),
                    attempt(other_user_id, second_room, second_offset),
                ),
                timeout=10,
            )
        responses = sorted(responses, key=lambda response: response.status_code)
        if scenario in ("same_slot", "overlapping_slots"):
            assert [response.status_code for response in responses] == [201, 409]
            assert responses[1].json()["error"]["code"] == "SLOT_TAKEN"
            assert overlap_results == [False, True]
        else:
            assert [response.status_code for response in responses] == [201, 201]
            assert overlap_results == [False, False]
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
