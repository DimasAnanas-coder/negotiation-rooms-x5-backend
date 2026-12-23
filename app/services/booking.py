from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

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
    NonWorkingDayError,
    ResourceInactiveError,
    ResourceNotFoundError,
    SlotTakenError,
)
from app.services.idempotency import booking_request_hash, replay_booking
from app.services.models import Booking, CreateBookingData, User
from app.services.ports import CalendarPort, UnitOfWorkPort

MOSCOW_TZ = timezone(timedelta(hours=3), "MSK")
MIN_DURATION = timedelta(minutes=15)
MAX_DURATION = timedelta(hours=8)
MAX_ACTIVE_BOOKINGS = 5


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

            now = datetime.now(timezone.utc)
            if data.starts_at <= now:
                raise BookingStartInPastError()

            resource = await self.unit_of_work.resources.get_by_id(data.resource_id)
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
