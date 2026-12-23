from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest

from app.core.exceptions import ErrorType
from app.services.booking import BookingService
from app.services.exceptions import (
    AuthenticationRequiredError,
    BookingCommentTooLongError,
    BookingDurationTooLongError,
    BookingDurationTooShortError,
    BookingEndBeforeStartError,
    BookingLimitReachedError,
    BookingResourceIdError,
    BookingStartAlignmentError,
    BookingStartInPastError,
    BookingTimezoneRequiredError,
    IdempotencyMismatchError,
    NonWorkingDayError,
    ResourceInactiveError,
    ResourceNotFoundError,
    SlotTakenError,
)
from app.services.idempotency import booking_request_hash
from app.services.models import (
    Booking,
    BookingIdempotency,
    BookingStatus,
    CalendarDay,
    CreateBookingData,
    Resource,
    User,
    UserRole,
)
from app.services.ports import (
    BookingIdempotencyRepositoryPort,
    BookingRepositoryPort,
    CalendarPort,
    ResourceRepositoryPort,
    UserRepositoryPort,
)

pytestmark = pytest.mark.asyncio
START = datetime(2030, 1, 1, 10, tzinfo=timezone.utc)
END = START + timedelta(hours=1)
USER = User(2, "alice", "unused", UserRole.EMPLOYEE)
RESOURCE = Resource(42, "Room", 10, True, START)
DATA = CreateBookingData(RESOURCE.id, START, END, "Meeting")
BOOKING = Booking(
    1, RESOURCE.id, USER.id, START, END, BookingStatus.PENDING, DATA.comment, START
)


@pytest.fixture
def service():
    unit_of_work = Mock()
    unit_of_work.users = AsyncMock(spec=UserRepositoryPort)
    unit_of_work.resources = AsyncMock(spec=ResourceRepositoryPort)
    unit_of_work.bookings = AsyncMock(spec=BookingRepositoryPort)
    unit_of_work.idempotency = AsyncMock(spec=BookingIdempotencyRepositoryPort)
    unit_of_work.in_transaction = False
    unit_of_work.users.get_by_id_for_update.return_value = USER
    unit_of_work.resources.get_by_id.return_value = RESOURCE
    unit_of_work.bookings.has_overlap.return_value = False
    unit_of_work.bookings.count_active_by_user.return_value = 0
    unit_of_work.bookings.create.return_value = BOOKING
    unit_of_work.idempotency.get.return_value = None

    @asynccontextmanager
    async def begin():
        assert not unit_of_work.in_transaction
        unit_of_work.in_transaction = True
        try:
            yield
        finally:
            unit_of_work.in_transaction = False

    unit_of_work.begin.side_effect = begin
    calendar = AsyncMock(spec=CalendarPort)

    async def get_day(day):
        assert not unit_of_work.in_transaction
        return CalendarDay(True)

    calendar.get_day.side_effect = get_day
    return BookingService(unit_of_work, calendar)


async def test_create_checks_and_saves_booking(service):
    key = uuid4()
    uow = service.unit_of_work

    assert await service.create(USER, DATA, key) == BOOKING
    assert uow.begin.call_count == 2
    assert uow.idempotency.get.await_args_list == [call(USER.id, key)] * 2
    uow.users.get_by_id_for_update.assert_awaited_once_with(USER.id)
    uow.resources.get_by_id.assert_awaited_once_with(RESOURCE.id)
    uow.bookings.has_overlap.assert_awaited_once_with(RESOURCE.id, START, END)
    uow.bookings.count_active_by_user.assert_awaited_once()
    uow.bookings.create.assert_awaited_once_with(USER.id, DATA, calendar_data_stale=False)
    uow.idempotency.save.assert_awaited_once_with(key, booking_request_hash(DATA), BOOKING)
    service.calendar.get_day.assert_awaited_once_with(START.date())


@pytest.mark.parametrize(
    "data,error_type,field",
    [
        (replace(DATA, resource_id=0), BookingResourceIdError, "resource_id"),
        (replace(DATA, resource_id=2**63), BookingResourceIdError, "resource_id"),
        (replace(DATA, comment="x" * 501), BookingCommentTooLongError, "comment"),
        (
            replace(DATA, starts_at=START.replace(year=2000)),
            BookingStartInPastError,
            "starts_at",
        ),
        (replace(DATA, ends_at=START), BookingEndBeforeStartError, "ends_at"),
        (
            replace(DATA, ends_at=START - timedelta(minutes=15)),
            BookingEndBeforeStartError,
            "ends_at",
        ),
        (
            replace(DATA, ends_at=START + timedelta(minutes=14)),
            BookingDurationTooShortError,
            "ends_at",
        ),
        (
            replace(DATA, ends_at=START + timedelta(hours=8, seconds=1)),
            BookingDurationTooLongError,
            "ends_at",
        ),
        (
            replace(DATA, starts_at=START + timedelta(minutes=1)),
            BookingStartAlignmentError,
            "starts_at",
        ),
        (
            replace(DATA, starts_at=START + timedelta(seconds=1)),
            BookingStartAlignmentError,
            "starts_at",
        ),
        (
            replace(DATA, starts_at=START + timedelta(microseconds=1)),
            BookingStartAlignmentError,
            "starts_at",
        ),
        (
            replace(DATA, starts_at=START.replace(tzinfo=None)),
            BookingTimezoneRequiredError,
            "starts_at",
        ),
        (
            replace(DATA, ends_at=END.replace(tzinfo=None)),
            BookingTimezoneRequiredError,
            "ends_at",
        ),
    ],
)
async def test_invalid_data(service, data, error_type, field):
    with pytest.raises(error_type) as error:
        await service.create(USER, data, uuid4())

    assert error.value.error_type is ErrorType.VALIDATION_ERROR
    assert error.value.message == "Некорректные данные запроса"
    assert error.value.details[0].field == field
    service.calendar.get_day.assert_not_awaited()
    service.unit_of_work.bookings.create.assert_not_awaited()
    service.unit_of_work.idempotency.save.assert_not_awaited()


@pytest.mark.parametrize("duration", [timedelta(minutes=15), timedelta(hours=8)])
async def test_duration_boundaries(service, duration):
    data = replace(DATA, ends_at=START + duration, comment="x" * 500)
    await service.create(USER, data, uuid4())
    service.unit_of_work.bookings.create.assert_awaited_once_with(
        USER.id, data, calendar_data_stale=False
    )


@pytest.mark.parametrize(
    "repository,method,value,error_type",
    [
        ("users", "get_by_id_for_update", None, AuthenticationRequiredError),
        ("resources", "get_by_id", None, ResourceNotFoundError),
        ("resources", "get_by_id", replace(RESOURCE, is_active=False), ResourceInactiveError),
        ("bookings", "has_overlap", True, SlotTakenError),
        ("bookings", "count_active_by_user", 5, BookingLimitReachedError),
    ],
)
async def test_repository_checks(service, repository, method, value, error_type):
    uow = service.unit_of_work
    getattr(getattr(uow, repository), method).return_value = value

    with pytest.raises(error_type):
        await service.create(USER, DATA, uuid4())

    uow.bookings.create.assert_not_awaited()
    uow.idempotency.save.assert_not_awaited()


@pytest.mark.parametrize("ends_after_midnight", [False, True])
async def test_calendar_checks_moscow_dates_and_half_open_interval(service, ends_after_midnight):
    midnight = START.replace(hour=21)
    data = replace(
        DATA,
        starts_at=midnight - timedelta(hours=1),
        ends_at=midnight + timedelta(minutes=15 if ends_after_midnight else 0),
    )
    service.calendar.get_day.side_effect = [
        CalendarDay(True),
        CalendarDay(True, is_stale=True),
    ]

    await service.create(USER, data, uuid4())

    expected = [call(START.date())]
    if ends_after_midnight:
        expected.append(call(START.date() + timedelta(days=1)))
    assert service.calendar.get_day.await_args_list == expected
    service.unit_of_work.bookings.create.assert_awaited_once_with(
        USER.id, data, calendar_data_stale=ends_after_midnight
    )


async def test_non_working_day_rejected(service):
    service.calendar.get_day.side_effect = [CalendarDay(True), CalendarDay(False)]
    midnight = START.replace(hour=21)
    data = replace(
        DATA,
        starts_at=midnight - timedelta(hours=1),
        ends_at=midnight + timedelta(hours=1),
    )

    with pytest.raises(NonWorkingDayError) as error:
        await service.create(USER, data, uuid4())
    assert error.value.code == "NON_WORKING_DAY"
    assert error.value.message == "Некорректные данные запроса"
    assert error.value.details[0].message == "Дата 02.01.2030 является нерабочим днём"
    service.unit_of_work.bookings.create.assert_not_awaited()


async def test_replay_precedes_time_and_calendar_validation(service):
    key = uuid4()
    data = replace(DATA, starts_at=START.replace(year=2000), ends_at=END.replace(year=2000))
    booking = replace(BOOKING, starts_at=data.starts_at, ends_at=data.ends_at)
    service.unit_of_work.idempotency.get.return_value = BookingIdempotency(
        USER.id, key, booking_request_hash(data), booking.id, booking, START
    )

    assert await service.create(USER, data, key) == booking
    service.calendar.get_day.assert_not_awaited()
    service.unit_of_work.users.get_by_id_for_update.assert_not_awaited()
    service.unit_of_work.bookings.create.assert_not_awaited()

    with pytest.raises(IdempotencyMismatchError):
        await service.create(USER, replace(data, comment="different"), key)
    service.calendar.get_day.assert_not_awaited()


async def test_replay_after_lock_precedes_calendar_rejection(service):
    key = uuid4()
    record = BookingIdempotency(
        USER.id, key, booking_request_hash(DATA), BOOKING.id, BOOKING, START
    )
    service.unit_of_work.idempotency.get.side_effect = [None, record]
    service.calendar.get_day.side_effect = [CalendarDay(False)]

    assert await service.create(USER, DATA, key) == BOOKING
    service.unit_of_work.users.get_by_id_for_update.assert_awaited_once_with(USER.id)
    service.unit_of_work.bookings.create.assert_not_awaited()
    service.unit_of_work.idempotency.save.assert_not_awaited()
