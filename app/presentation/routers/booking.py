from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Request, Response, status

from app.dependencies.auth import get_current_user
from app.dependencies.booking import get_booking_service
from app.presentation.mappers.booking import (
    to_filters,
    to_list_response,
    to_response,
    to_service,
    to_sort,
)
from app.presentation.schemas.booking import (
    BookingListQuery,
    BookingListResponse,
    BookingResponse,
    CreateBookingRequest,
)
from app.presentation.schemas.errors import ErrorResponse
from app.services.booking import BookingService
from app.services.models import User

router = APIRouter(
    prefix="/bookings",
    tags=["bookings"],
    responses={401: {"model": ErrorResponse}, 422: {"model": ErrorResponse}},
)

BookingId = Annotated[int, Path(ge=1, le=2**63 - 1)]


@router.get(
    "",
    response_model=BookingListResponse,
    operation_id="listBookings",
    summary="Список броней",
    responses={400: {"model": ErrorResponse}},
)
async def list_bookings(
    query: Annotated[BookingListQuery, Query()],
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingListResponse:
    page = await service.list(
        current_user,
        limit=query.limit,
        offset=query.offset,
        filters=to_filters(query),
        sort=to_sort(query.sort),
    )
    return to_list_response(page)


@router.post(
    "",
    response_model=BookingResponse,
    status_code=status.HTTP_201_CREATED,
    operation_id="createBooking",
    summary="Создать бронь",
    responses={
        201: {
            "headers": {
                "Location": {
                    "description": "URL созданной брони",
                    "schema": {"type": "string", "format": "uri-reference"},
                }
            }
        },
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def create_booking(
    payload: CreateBookingRequest,
    request: Request,
    response: Response,
    idempotency_key: Annotated[UUID, Header(alias="Idempotency-Key")],
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingResponse:
    booking = await service.create(current_user, to_service(payload), idempotency_key)
    response.headers["Location"] = str(request.url_for("get_booking", booking_id=booking.id))
    return to_response(booking)


@router.get(
    "/{booking_id}",
    response_model=BookingResponse,
    operation_id="getBooking",
    summary="Получить бронь",
    responses={403: {"model": ErrorResponse}, 404: {"model": ErrorResponse}},
)
async def get_booking(
    booking_id: BookingId,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingResponse:
    return to_response(await service.get_by_id(current_user, booking_id))


@router.post(
    "/{booking_id}/confirm",
    response_model=BookingResponse,
    operation_id="confirmBooking",
    summary="Подтвердить бронь",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def confirm_booking(
    booking_id: BookingId,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingResponse:
    return to_response(await service.confirm(current_user, booking_id))


@router.post(
    "/{booking_id}/cancel",
    response_model=BookingResponse,
    operation_id="cancelBooking",
    summary="Отменить бронь",
    responses={
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
    },
)
async def cancel_booking(
    booking_id: BookingId,
    current_user: Annotated[User, Depends(get_current_user)],
    service: Annotated[BookingService, Depends(get_booking_service)],
) -> BookingResponse:
    return to_response(await service.cancel(current_user, booking_id))
