from app.presentation.schemas.booking import (
    BookingListQuery,
    BookingListResponse,
    BookingResponse,
    CreateBookingRequest,
)
from app.presentation.schemas.pagination import Pagination
from app.services.exceptions import InvalidBookingSortError
from app.services.models import Booking, BookingFilters, BookingSort, CreateBookingData, Page


def to_service(request: CreateBookingRequest) -> CreateBookingData:
    return CreateBookingData(
        resource_id=request.resource_id,
        starts_at=request.starts_at,
        ends_at=request.ends_at,
        comment=request.comment,
    )


def to_filters(query: BookingListQuery) -> BookingFilters:
    return BookingFilters(
        resource_id=query.resource_id,
        status=query.status,
        starts_from=query.starts_from,
        starts_to=query.starts_to,
    )


def to_sort(sort: str) -> BookingSort:
    try:
        return BookingSort(sort)
    except ValueError as error:
        raise InvalidBookingSortError() from error


def to_response(booking: Booking) -> BookingResponse:
    return BookingResponse(
        id=booking.id,
        resource_id=booking.resource_id,
        user_id=booking.user_id,
        starts_at=booking.starts_at,
        ends_at=booking.ends_at,
        status=booking.status,
        comment=booking.comment,
        created_at=booking.created_at,
        calendar_data_stale=booking.calendar_data_stale,
    )


def to_list_response(page: Page[Booking]) -> BookingListResponse:
    return BookingListResponse(
        data=[to_response(booking) for booking in page.data],
        pagination=Pagination(
            total=page.total,
            limit=page.limit,
            offset=page.offset,
            has_more=page.has_more,
        ),
    )
