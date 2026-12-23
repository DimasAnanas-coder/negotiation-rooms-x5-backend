from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import ColumnElement, exists, func, literal_column, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ApplicationError, ErrorType
from app.infrastructure.mappers.booking import to_service
from app.infrastructure.models import Booking as BookingORM
from app.infrastructure.repositories.exceptions import RepositoryError
from app.services.exceptions import SlotTakenError
from app.services.models import (
    Booking,
    BookingFilters,
    BookingSort,
    BookingStatus,
    CreateBookingData,
)

ACTIVE_STATUSES = (BookingStatus.PENDING, BookingStatus.CONFIRMED)

SORT_ORDER = {
    BookingSort.STARTS_AT: (BookingORM.starts_at.asc(), BookingORM.id.asc()),
    BookingSort.STARTS_AT_DESC: (BookingORM.starts_at.desc(), BookingORM.id.desc()),
    BookingSort.CREATED_AT: (BookingORM.created_at.asc(), BookingORM.id.asc()),
    BookingSort.CREATED_AT_DESC: (BookingORM.created_at.desc(), BookingORM.id.desc()),
}


def _booking_filters(user_id: int, filters: BookingFilters) -> list[ColumnElement[bool]]:
    conditions = [BookingORM.user_id == user_id]
    if filters.resource_id is not None:
        conditions.append(BookingORM.resource_id == filters.resource_id)
    if filters.status is not None:
        conditions.append(BookingORM.status == filters.status)
    if filters.starts_from is not None:
        conditions.append(BookingORM.starts_at >= filters.starts_from)
    if filters.starts_to is not None:
        conditions.append(BookingORM.starts_at < filters.starts_to)
    return conditions


def _overlap_conditions(
    resource_id: int, starts_at: datetime, ends_at: datetime
) -> list[ColumnElement[bool]]:
    stored_range = func.tstzrange(
        BookingORM.starts_at, BookingORM.ends_at, literal_column("'[)'")
    )
    requested_range = func.tstzrange(starts_at, ends_at, literal_column("'[)'"))
    return [
        BookingORM.resource_id == resource_id,
        BookingORM.status.in_(ACTIVE_STATUSES),
        stored_range.bool_op("&&")(requested_range),
    ]


def _map_integrity_error(error: IntegrityError) -> ApplicationError:
    original = error.orig
    constraint_name = getattr(original.__cause__, "constraint_name", None)
    if (
        getattr(original, "sqlstate", None) == "23P01"
        and constraint_name == "ex_bookings_resource_time"
    ):
        return SlotTakenError()
    return RepositoryError(
        ErrorType.INTERNAL_ERROR, "INTERNAL_ERROR", "Не удалось сохранить бронирование"
    )


class BookingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self, user_id: int, data: CreateBookingData, calendar_data_stale: bool = False
    ) -> Booking:
        booking = BookingORM(
            user_id=user_id,
            resource_id=data.resource_id,
            starts_at=data.starts_at,
            ends_at=data.ends_at,
            comment=data.comment,
            calendar_data_stale=calendar_data_stale,
        )
        self.session.add(booking)
        try:
            await self.session.flush()
        except IntegrityError as error:
            raise _map_integrity_error(error) from error
        return to_service(booking)

    async def get_by_id(self, booking_id: int) -> Booking | None:
        booking = await self.session.get(BookingORM, booking_id)
        return to_service(booking) if booking is not None else None

    async def get_by_id_for_update(self, booking_id: int) -> Booking | None:
        statement = (
            select(BookingORM)
            .where(BookingORM.id == booking_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        booking = await self.session.scalar(statement)
        return to_service(booking) if booking is not None else None

    async def list(
        self,
        user_id: int,
        limit: int,
        offset: int,
        filters: BookingFilters = BookingFilters(),
        sort: BookingSort = BookingSort.STARTS_AT,
    ) -> Sequence[Booking]:
        statement = (
            select(BookingORM)
            .where(*_booking_filters(user_id, filters))
            .order_by(*SORT_ORDER[sort])
            .limit(limit)
            .offset(offset)
        )
        bookings = await self.session.scalars(statement)
        return [to_service(booking) for booking in bookings.all()]

    async def count(self, user_id: int, filters: BookingFilters = BookingFilters()) -> int:
        statement = select(func.count()).select_from(BookingORM).where(
            *_booking_filters(user_id, filters)
        )
        result = await self.session.execute(statement)
        return result.scalar_one()

    async def count_active_by_user(self, user_id: int, now: datetime) -> int:
        statement = select(func.count()).select_from(BookingORM).where(
            BookingORM.user_id == user_id,
            BookingORM.status.in_(ACTIVE_STATUSES),
            BookingORM.ends_at > now,
        )
        result = await self.session.execute(statement)
        return result.scalar_one()

    async def has_overlap(
        self, resource_id: int, starts_at: datetime, ends_at: datetime
    ) -> bool:
        statement = select(
            exists().where(*_overlap_conditions(resource_id, starts_at, ends_at))
        )
        return bool(await self.session.scalar(statement))

    async def list_active_overlapping(
        self, resource_id: int, starts_at: datetime, ends_at: datetime
    ) -> Sequence[Booking]:
        statement = (
            select(BookingORM)
            .where(*_overlap_conditions(resource_id, starts_at, ends_at))
            .order_by(BookingORM.starts_at, BookingORM.id)
        )
        bookings = await self.session.scalars(statement)
        return [to_service(booking) for booking in bookings.all()]

    async def update_status(
        self, booking_id: int, status: BookingStatus
    ) -> Booking | None:
        statement = (
            update(BookingORM)
            .where(BookingORM.id == booking_id)
            .values(status=status)
            .returning(BookingORM)
        )
        try:
            booking = await self.session.scalar(statement)
        except IntegrityError as error:
            raise _map_integrity_error(error) from error
        return to_service(booking) if booking is not None else None

    async def cancel_expired_pending(self, cutoff: datetime) -> int:
        statement = (
            update(BookingORM)
            .where(
                BookingORM.status == BookingStatus.PENDING,
                BookingORM.created_at <= cutoff,
            )
            .values(status=BookingStatus.CANCELLED)
        )
        result = await self.session.execute(statement)
        return result.rowcount
