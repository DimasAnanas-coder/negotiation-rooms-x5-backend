import hashlib
import json
from datetime import timezone

from app.services.exceptions import (
    BookingTimezoneRequiredError,
    IdempotencyMismatchError,
)
from app.services.models import Booking, BookingIdempotency, CreateBookingData


def booking_request_hash(data: CreateBookingData) -> str:
    if data.starts_at.utcoffset() is None:
        raise BookingTimezoneRequiredError("starts_at")
    if data.ends_at.utcoffset() is None:
        raise BookingTimezoneRequiredError("ends_at")

    payload = {
        "resource_id": data.resource_id,
        "starts_at": data.starts_at.astimezone(timezone.utc).isoformat(),
        "ends_at": data.ends_at.astimezone(timezone.utc).isoformat(),
        "comment": data.comment,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def replay_booking(record: BookingIdempotency, request_hash: str) -> Booking:
    if record.request_hash != request_hash:
        raise IdempotencyMismatchError()
    return record.response
