from app.infrastructure.models import Booking as BookingORM
from app.services.models import Booking


def to_service(model: BookingORM) -> Booking:
    return Booking(
        id=model.id,
        resource_id=model.resource_id,
        user_id=model.user_id,
        starts_at=model.starts_at,
        ends_at=model.ends_at,
        status=model.status,
        comment=model.comment,
        created_at=model.created_at,
        calendar_data_stale=model.calendar_data_stale,
    )
