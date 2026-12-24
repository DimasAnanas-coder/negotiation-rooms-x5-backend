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
    BookingAccessForbiddenError,
    BookingCommentTooLongError,
    BookingConfirmationExpiredError,
    BookingDurationTooLongError,
    BookingDurationTooShortError,
    BookingEndBeforeStartError,
    BookingInvalidStateError,
    BookingLimitReachedError,
    BookingNotFoundError,
    BookingResourceIdError,
    BookingStartAlignmentError,
    BookingStartInPastError,
    BookingTimezoneRequiredError,
    ForbiddenError,
    IdempotencyMismatchError,
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    NonWorkingDayError,
    ResourceInactiveError,
    ResourceNotFoundError,
    SlotTakenError,
)
from app.services.idempotency import booking_request_hash
from app.services.models import (
    Booking,
    BookingFilters,
    BookingIdempotency,
    BookingSort,
    BookingStatus,
    CalendarDay,
    CreateBookingData,
    Page,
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
    unit_of_work.resources.get_by_id_for_update.return_value = RESOURCE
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


@pytest.mark.parametrize("role", [UserRole.EMPLOYEE, UserRole.ADMIN])
async def test_get_own_booking(service, role):
    user = replace(USER, role=role)
    service.unit_of_work.bookings.get_by_id.return_value = BOOKING

    assert await service.get_by_id(user, BOOKING.id) == BOOKING
    service.unit_of_work.bookings.get_by_id.assert_awaited_once_with(BOOKING.id)
    service.unit_of_work.bookings.get_by_id_for_update.assert_not_awaited()
    service.calendar.get_day.assert_not_awaited()


async def test_get_missing_booking(service):
    service.unit_of_work.bookings.get_by_id.return_value = None

    with pytest.raises(BookingNotFoundError) as error:
        await service.get_by_id(USER, 999)

    assert error.value.error_type is ErrorType.NOT_FOUND
    assert error.value.code == "NOT_FOUND"


@pytest.mark.parametrize("booking_id", [0, -1, 2**63])
async def test_get_out_of_range_booking_id(service, booking_id):
    with pytest.raises(BookingNotFoundError):
        await service.get_by_id(USER, booking_id)
    service.unit_of_work.bookings.get_by_id.assert_not_awaited()


@pytest.mark.parametrize("role", [UserRole.EMPLOYEE, UserRole.ADMIN])
async def test_get_foreign_booking_forbidden(service, role):
    user = replace(USER, id=USER.id + 1, role=role)
    service.unit_of_work.bookings.get_by_id.return_value = BOOKING

    with pytest.raises(BookingAccessForbiddenError) as error:
        await service.get_by_id(user, BOOKING.id)

    assert isinstance(error.value, ForbiddenError)
    assert error.value.error_type is ErrorType.FORBIDDEN
    assert error.value.code == "FORBIDDEN"


@pytest.mark.parametrize("sort", list(BookingSort))
async def test_list_uses_owner_filters_and_sort(service, sort):
    filters = BookingFilters(RESOURCE.id, BookingStatus.PENDING, START, END)
    repository = service.unit_of_work.bookings
    repository.count.return_value = 3
    repository.list.return_value = [BOOKING]

    page = await service.list(USER, limit=1, offset=1, filters=filters, sort=sort)

    assert page == Page([BOOKING], total=3, limit=1, offset=1)
    assert page.has_more
    repository.count.assert_awaited_once_with(USER.id, filters)
    repository.list.assert_awaited_once_with(USER.id, 1, 1, filters, sort)
    assert service.unit_of_work.begin.call_count == 1
    service.calendar.get_day.assert_not_awaited()


async def test_list_default_pagination(service):
    repository = service.unit_of_work.bookings
    repository.count.return_value = 1
    repository.list.return_value = [BOOKING]

    page = await service.list(USER)

    assert page == Page([BOOKING], total=1, limit=20, offset=0)
    assert not page.has_more
    repository.list.assert_awaited_once_with(
        USER.id, 20, 0, BookingFilters(), BookingSort.STARTS_AT
    )


async def test_list_caps_limit_for_admin(service):
    admin = replace(USER, role=UserRole.ADMIN)
    repository = service.unit_of_work.bookings
    repository.count.return_value = 1
    repository.list.return_value = [BOOKING]

    page = await service.list(admin, limit=99999)

    assert page.limit == 100
    repository.count.assert_awaited_once_with(admin.id, BookingFilters())
    repository.list.assert_awaited_once_with(
        admin.id, 100, 0, BookingFilters(), BookingSort.STARTS_AT
    )


@pytest.mark.parametrize("total,offset", [(0, 0), (3, 3), (3, 10**30)])
async def test_list_empty_page(service, total, offset):
    repository = service.unit_of_work.bookings
    repository.count.return_value = total

    page = await service.list(USER, offset=offset)

    assert page == Page([], total=total, limit=20, offset=offset)
    assert not page.has_more
    repository.list.assert_not_awaited()


@pytest.mark.parametrize(
    "limit,offset,filters,error_type,field",
    [
        (0, 0, BookingFilters(), InvalidPaginationLimitError, "limit"),
        (1, -1, BookingFilters(), InvalidPaginationOffsetError, "offset"),
        (1, 0, BookingFilters(resource_id=2**63), BookingResourceIdError, "resource_id"),
        (
            1,
            0,
            BookingFilters(resource_id=-(2**63) - 1),
            BookingResourceIdError,
            "resource_id",
        ),
        (
            1,
            0,
            BookingFilters(starts_from=START.replace(tzinfo=None)),
            BookingTimezoneRequiredError,
            "from",
        ),
        (
            1,
            0,
            BookingFilters(starts_to=END.replace(tzinfo=None)),
            BookingTimezoneRequiredError,
            "to",
        ),
    ],
)
async def test_list_rejects_invalid_parameters(
    service, limit, offset, filters, error_type, field
):
    with pytest.raises(error_type) as error:
        await service.list(USER, limit=limit, offset=offset, filters=filters)

    assert error.value.error_type is ErrorType.VALIDATION_ERROR
    assert error.value.details[0].field == field
    service.unit_of_work.begin.assert_not_called()
    service.unit_of_work.bookings.count.assert_not_awaited()


@pytest.mark.parametrize(
    "action,status,target_status",
    [
        ("confirm", BookingStatus.PENDING, BookingStatus.CONFIRMED),
        ("cancel", BookingStatus.PENDING, BookingStatus.CANCELLED),
        ("cancel", BookingStatus.CONFIRMED, BookingStatus.CANCELLED),
    ],
)
async def test_valid_status_transition(service, action, status, target_status):
    uow = service.unit_of_work
    booking = replace(BOOKING, status=status, created_at=datetime.now(timezone.utc))
    expected = replace(booking, status=target_status)

    async def get_locked(booking_id):
        assert uow.in_transaction
        assert booking_id == booking.id
        return booking

    async def update_status(booking_id, status):
        assert uow.in_transaction
        assert booking_id == booking.id
        assert status is target_status
        uow.bookings.get_by_id_for_update.assert_awaited_once_with(booking.id)
        return expected

    uow.bookings.get_by_id_for_update.side_effect = get_locked
    uow.bookings.update_status.side_effect = update_status

    assert await getattr(service, action)(USER, booking.id) == expected
    uow.begin.assert_called_once_with()
    uow.bookings.update_status.assert_awaited_once_with(booking.id, target_status)
    uow.bookings.get_by_id.assert_not_awaited()
    uow.idempotency.get.assert_not_awaited()
    uow.idempotency.save.assert_not_awaited()
    service.calendar.get_day.assert_not_awaited()


@pytest.mark.parametrize(
    "action,status",
    [
        ("confirm", BookingStatus.CONFIRMED),
        ("confirm", BookingStatus.CANCELLED),
        ("cancel", BookingStatus.CANCELLED),
    ],
)
async def test_invalid_status_transition(service, action, status):
    repository = service.unit_of_work.bookings
    repository.get_by_id_for_update.return_value = replace(BOOKING, status=status)

    with pytest.raises(BookingInvalidStateError) as error:
        await getattr(service, action)(USER, BOOKING.id)

    assert error.value.error_type is ErrorType.CONFLICT
    assert error.value.code == "INVALID_STATE"
    repository.update_status.assert_not_awaited()


@pytest.mark.parametrize("action", ["confirm", "cancel"])
async def test_change_status_missing_booking(service, action):
    repository = service.unit_of_work.bookings
    repository.get_by_id_for_update.return_value = None

    with pytest.raises(BookingNotFoundError):
        await getattr(service, action)(USER, BOOKING.id)

    repository.update_status.assert_not_awaited()


@pytest.mark.parametrize("action", ["confirm", "cancel"])
@pytest.mark.parametrize("booking_id", [0, -1, 2**63])
async def test_change_status_out_of_range_id(service, action, booking_id):
    with pytest.raises(BookingNotFoundError):
        await getattr(service, action)(USER, booking_id)
    service.unit_of_work.bookings.get_by_id_for_update.assert_not_awaited()
    service.unit_of_work.bookings.update_status.assert_not_awaited()


@pytest.mark.parametrize("action", ["confirm", "cancel"])
@pytest.mark.parametrize("role", [UserRole.EMPLOYEE, UserRole.ADMIN])
async def test_change_status_foreign_booking(service, action, role):
    repository = service.unit_of_work.bookings
    repository.get_by_id_for_update.return_value = BOOKING
    other_user = replace(USER, id=USER.id + 1, role=role)

    with pytest.raises(BookingAccessForbiddenError):
        await getattr(service, action)(other_user, BOOKING.id)

    repository.update_status.assert_not_awaited()


@pytest.mark.parametrize(
    "elapsed,expired",
    [
        (timedelta(minutes=15) - timedelta(microseconds=1), False),
        (timedelta(minutes=15), True),
        (timedelta(minutes=16), True),
    ],
)
async def test_confirmation_deadline(service, monkeypatch, elapsed, expired):
    now = START - timedelta(days=1)
    clock = Mock(wraps=datetime)
    clock.now.return_value = now
    monkeypatch.setattr("app.services.booking.datetime", clock)
    repository = service.unit_of_work.bookings
    booking = replace(BOOKING, created_at=now - elapsed)
    repository.get_by_id_for_update.return_value = booking
    confirmed = replace(booking, status=BookingStatus.CONFIRMED)
    repository.update_status.return_value = confirmed

    if expired:
        with pytest.raises(BookingConfirmationExpiredError) as error:
            await service.confirm(USER, booking.id)
        assert error.value.error_type is ErrorType.CONFLICT
        assert error.value.code == "INVALID_STATE"
        repository.update_status.assert_not_awaited()
    else:
        assert await service.confirm(USER, booking.id) == confirmed
        repository.update_status.assert_awaited_once_with(booking.id, BookingStatus.CONFIRMED)


async def test_confirmation_expires_while_waiting_for_lock(service, monkeypatch):
    deadline = START - timedelta(days=1)
    booking = replace(BOOKING, created_at=deadline - timedelta(minutes=15))
    clock = Mock(wraps=datetime)
    clock.now.return_value = deadline - timedelta(microseconds=1)
    monkeypatch.setattr("app.services.booking.datetime", clock)
    repository = service.unit_of_work.bookings

    async def get_locked(booking_id):
        clock.now.return_value = deadline
        return booking

    repository.get_by_id_for_update.side_effect = get_locked

    with pytest.raises(BookingConfirmationExpiredError):
        await service.confirm(USER, booking.id)
    repository.update_status.assert_not_awaited()


async def test_owner_can_cancel_expired_pending_booking(service):
    booking = replace(BOOKING, created_at=datetime.now(timezone.utc) - timedelta(minutes=16))
    repository = service.unit_of_work.bookings
    repository.get_by_id_for_update.return_value = booking
    cancelled = replace(booking, status=BookingStatus.CANCELLED)
    repository.update_status.return_value = cancelled

    assert await service.cancel(USER, booking.id) == cancelled
    repository.update_status.assert_awaited_once_with(booking.id, BookingStatus.CANCELLED)


async def test_cancel_expired_pending_uses_confirmation_deadline(service, monkeypatch):
    clock = Mock(wraps=datetime)
    clock.now.return_value = START
    monkeypatch.setattr("app.services.booking.datetime", clock)
    repository = service.unit_of_work.bookings

    async def cancel_expired(cutoff):
        assert service.unit_of_work.in_transaction
        assert cutoff == START - timedelta(minutes=15)
        return 3

    repository.cancel_expired_pending.side_effect = cancel_expired

    assert await service.cancel_expired_pending() == 3
    service.unit_of_work.begin.assert_called_once_with()
    repository.cancel_expired_pending.assert_awaited_once_with(START - timedelta(minutes=15))
    service.calendar.get_day.assert_not_awaited()


async def test_create_checks_and_saves_booking(service):
    key = uuid4()
    uow = service.unit_of_work

    assert await service.create(USER, DATA, key) == BOOKING
    assert uow.begin.call_count == 2
    assert uow.idempotency.get.await_args_list == [call(USER.id, key)] * 2
    uow.users.get_by_id_for_update.assert_awaited_once_with(USER.id)
    uow.resources.get_by_id_for_update.assert_awaited_once_with(RESOURCE.id)
    uow.resources.get_by_id.assert_not_awaited()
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
        ("resources", "get_by_id_for_update", None, ResourceNotFoundError),
        ("resources", "get_by_id_for_update", replace(RESOURCE, is_active=False), ResourceInactiveError),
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
