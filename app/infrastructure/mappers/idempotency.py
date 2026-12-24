from datetime import datetime
from typing import Any

from app.infrastructure.models import BookingIdempotency as BookingIdempotencyORM
from app.services.models import Booking, BookingIdempotency, BookingStatus


def to_snapshot(booking: Booking) -> dict[str, Any]:
    return {
        "id": booking.id,
        "resource_id": booking.resource_id,
        "user_id": booking.user_id,
        "starts_at": booking.starts_at.isoformat(),
        "ends_at": booking.ends_at.isoformat(),
        "status": booking.status.value,
        "comment": booking.comment,
        "created_at": booking.created_at.isoformat(),
        "calendar_data_stale": booking.calendar_data_stale,
    }


def to_service(model: BookingIdempotencyORM) -> BookingIdempotency:
    snapshot = model.response
    booking = Booking(
        id=snapshot["id"],
        resource_id=snapshot["resource_id"],
        user_id=snapshot["user_id"],
        starts_at=datetime.fromisoformat(snapshot["starts_at"]),
        ends_at=datetime.fromisoformat(snapshot["ends_at"]),
        status=BookingStatus(snapshot["status"]),
        comment=snapshot["comment"],
        created_at=datetime.fromisoformat(snapshot["created_at"]),
        calendar_data_stale=snapshot["calendar_data_stale"],
    )
    return BookingIdempotency(
        user_id=model.user_id,
        key=model.key,
        request_hash=model.request_hash,
        booking_id=model.booking_id,
        response=booking,
        created_at=model.created_at,
    )
