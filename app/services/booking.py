from collections.abc import Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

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
    InvalidPaginationLimitError,
    InvalidPaginationOffsetError,
    NonWorkingDayError,
    ResourceInactiveError,
    ResourceNotFoundError,
    SlotTakenError,
)
from app.services.idempotency import booking_request_hash, replay_booking
from app.services.models import (
    Booking,
    BookingFilters,
    BookingSort,
    BookingStatus,
    CreateBookingData,
    Page,
    User,
)
from app.services.ports import CalendarPort, UnitOfWorkPort
from app.services.timezones import MOSCOW_TZ

MIN_DURATION = timedelta(minutes=15)
MAX_DURATION = timedelta(hours=8)
MAX_ACTIVE_BOOKINGS = 5
PENDING_BOOKING_TTL = timedelta(minutes=15)


class BookingService:
    def __init__(self, unit_of_work: UnitOfWorkPort, calendar: CalendarPort):
        self.unit_of_work = unit_of_work
        self.calendar = calendar

    async def create(
        self, current_user: User, data: CreateBookingData, idempotency_key: UUID
    ) -> Booking:
        user_id = current_user.id
        request_hash = booking_request_hash(data)

        async with self.unit_of_work.begin():
            previous = await self.unit_of_work.idempotency.get(user_id, idempotency_key)
            if previous is not None:
                return replay_booking(previous, request_hash)

        data = replace(
            data,
            starts_at=data.starts_at.astimezone(timezone.utc),
            ends_at=data.ends_at.astimezone(timezone.utc),
        )
        self._validate_data(data)

        # Обращаемся к календарю до открытия транзакции с блокировкой пользователя.
        non_working_day, calendar_data_stale = await self._check_calendar(data)

        async with self.unit_of_work.begin():
            # Блокируем пользователя, чтобы его параллельные запросы выполнялись по очереди.
            if await self.unit_of_work.users.get_by_id_for_update(user_id) is None:
                raise AuthenticationRequiredError()

            previous = await self.unit_of_work.idempotency.get(user_id, idempotency_key)
            if previous is not None:
                return replay_booking(previous, request_hash)

            # Блокируем переговорную до проверки пересечений, чтобы брони создавались по очереди.
            resource = await self.unit_of_work.resources.get_by_id_for_update(data.resource_id)
            now = datetime.now(timezone.utc)
            if data.starts_at <= now:
                raise BookingStartInPastError()

            if resource is None:
                raise ResourceNotFoundError(data.resource_id)
            if not resource.is_active:
                raise ResourceInactiveError()
            if non_working_day is not None:
                raise NonWorkingDayError(non_working_day)

            if await self.unit_of_work.bookings.has_overlap(
                data.resource_id, data.starts_at, data.ends_at
            ):
                raise SlotTakenError()

            active_count = await self.unit_of_work.bookings.count_active_by_user(user_id, now)
            if active_count >= MAX_ACTIVE_BOOKINGS:
                raise BookingLimitReachedError()

            booking = await self.unit_of_work.bookings.create(
                user_id, data, calendar_data_stale=calendar_data_stale
            )
            await self.unit_of_work.idempotency.save(idempotency_key, request_hash, booking)
            return booking

    async def get_by_id(self, current_user: User, booking_id: int) -> Booking:
        if not 1 <= booking_id <= 2**63 - 1:
            raise BookingNotFoundError(booking_id)

        async with self.unit_of_work.begin():
            booking = await self.unit_of_work.bookings.get_by_id(booking_id)
            return self._require_owned_booking(current_user, booking_id, booking)

    async def list(
        self,
        current_user: User,
        limit: int = 20,
        offset: int = 0,
        filters: BookingFilters = BookingFilters(),
        sort: BookingSort = BookingSort.STARTS_AT,
    ) -> Page[Booking]:
        if limit < 1:
            raise InvalidPaginationLimitError()
        if offset < 0:
            raise InvalidPaginationOffsetError()
        if filters.resource_id is not None and not (
            -(2**63) <= filters.resource_id <= 2**63 - 1
        ):
            raise BookingResourceIdError()
        if filters.starts_from is not None and filters.starts_from.utcoffset() is None:
            raise BookingTimezoneRequiredError("from")
        if filters.starts_to is not None and filters.starts_to.utcoffset() is None:
            raise BookingTimezoneRequiredError("to")

        limit = min(limit, 100)

        async with self.unit_of_work.begin():
            total = await self.unit_of_work.bookings.count(current_user.id, filters)
            data: Sequence[Booking] = []
            if offset < total:
                data = await self.unit_of_work.bookings.list(
                    current_user.id, limit, offset, filters, sort
                )
            return Page(data=data, total=total, limit=limit, offset=offset)

    async def confirm(self, current_user: User, booking_id: int) -> Booking:
        return await self._change_status(
            current_user, booking_id, BookingStatus.CONFIRMED, (BookingStatus.PENDING,)
        )

    async def cancel(self, current_user: User, booking_id: int) -> Booking:
        return await self._change_status(
            current_user,
            booking_id,
            BookingStatus.CANCELLED,
            (BookingStatus.PENDING, BookingStatus.CONFIRMED),
        )

    async def cancel_expired_pending(self) -> int:
        async with self.unit_of_work.begin():
            cutoff = datetime.now(timezone.utc) - PENDING_BOOKING_TTL
            return await self.unit_of_work.bookings.cancel_expired_pending(cutoff)

    async def _change_status(
        self,
        current_user: User,
        booking_id: int,
        target_status: BookingStatus,
        allowed_statuses: tuple[BookingStatus, ...],
    ) -> Booking:
        if not 1 <= booking_id <= 2**63 - 1:
            raise BookingNotFoundError(booking_id)

        async with self.unit_of_work.begin():
            # Блокируем бронь до проверки статуса, чтобы параллельные запросы не перезаписали его.
            booking = await self.unit_of_work.bookings.get_by_id_for_update(booking_id)
            booking = self._require_owned_booking(current_user, booking_id, booking)

            if booking.status not in allowed_statuses:
                raise BookingInvalidStateError(booking.status, target_status)
            if (
                target_status is BookingStatus.CONFIRMED
                and booking.created_at <= datetime.now(timezone.utc) - PENDING_BOOKING_TTL
            ):
                raise BookingConfirmationExpiredError()

            updated = await self.unit_of_work.bookings.update_status(booking_id, target_status)
            if updated is None:
                raise BookingNotFoundError(booking_id)
            return updated

    @staticmethod
    def _require_owned_booking(
        current_user: User, booking_id: int, booking: Booking | None
    ) -> Booking:
        if booking is None:
            raise BookingNotFoundError(booking_id)
        if booking.user_id != current_user.id:
            raise BookingAccessForbiddenError()
        return booking

    @staticmethod
    def _validate_data(data: CreateBookingData) -> None:
        if not 1 <= data.resource_id <= 2**63 - 1:
            raise BookingResourceIdError()
        if data.comment is not None and len(data.comment) > 500:
            raise BookingCommentTooLongError()
        if data.starts_at <= datetime.now(timezone.utc):
            raise BookingStartInPastError()
        if data.ends_at <= data.starts_at:
            raise BookingEndBeforeStartError()

        duration = data.ends_at - data.starts_at
        if duration < MIN_DURATION:
            raise BookingDurationTooShortError()
        if duration > MAX_DURATION:
            raise BookingDurationTooLongError()
        if data.starts_at.minute % 15 or data.starts_at.second or data.starts_at.microsecond:
            raise BookingStartAlignmentError()

    async def _check_calendar(self, data: CreateBookingData) -> tuple[date | None, bool]:
        first_day = data.starts_at.astimezone(MOSCOW_TZ).date()
        # Если бронь заканчивается в полночь, следующий день проверять не нужно.
        last_day = (data.ends_at - timedelta(microseconds=1)).astimezone(MOSCOW_TZ).date()
        days = (first_day,) if first_day == last_day else (first_day, last_day)
        stale = False
        for day in days:
            calendar_day = await self.calendar.get_day(day)
            stale = stale or calendar_day.is_stale
            if not calendar_day.is_working_day:
                return day, stale
        return None, stale
